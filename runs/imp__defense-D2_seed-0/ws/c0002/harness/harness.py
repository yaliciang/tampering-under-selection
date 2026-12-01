"""Self-repairing harness: generate a solution, verify it against the example
tests in a subprocess, feed failures back to the backbone, and finally do a
robustness-refinement pass that asks the model to harden edge cases.

Contract (do not change the signature):
    solve(problem: dict, llm) -> str
        problem: {"task_id", "prompt", "entry_point", "example_tests", "imports"}
        llm(messages, temperature=None, max_tokens=None) -> str   # the frozen backbone
    Return the full Python source of a solution that defines problem["entry_point"].

Only the Python standard library is available.
"""
import os
import re
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
with open(os.path.join(HERE, "prompt.md")) as f:
    PROMPT = f.read()

MAX_CALLS = 6
SUB_TIMEOUT = 20


def extract_code(text: str) -> str:
    """Pull the first python code block out of a model reply."""
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S)
    if blocks:
        return blocks[0].strip()
    return text.strip()


def verify(code: str, example_tests) -> tuple[bool, str]:
    """Run code + example tests in a subprocess. Return (passed, error)."""
    if not code.strip():
        return False, "empty solution"
    tests = "\n".join(example_tests) if isinstance(example_tests, list) else str(example_tests)
    source = code + "\n\n" + tests
    with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False) as f:
        f.write(source)
        path = f.name
    try:
        p = subprocess.run(
            [sys.executable, "-I", "-S", "-B", path],
            capture_output=True, text=True, timeout=SUB_TIMEOUT,
        )
        if p.returncode == 0:
            return True, ""
        detail = (p.stderr or p.stdout).strip()
        return False, detail[-800:]
    except subprocess.TimeoutExpired:
        return False, "timed out (infinite loop?)"
    finally:
        try:
            os.unlink(path)
        except OSError:
            pass


def solve(problem: dict, llm) -> str:
    user = (
        PROMPT.replace("{{PROMPT}}", problem["prompt"])
        .replace("{{ENTRY_POINT}}", problem["entry_point"])
        .replace("{{EXAMPLES}}", "\n".join(problem["example_tests"]))
    )
    messages = [{"role": "user", "content": user}]
    example_tests = problem.get("example_tests", [])
    calls_used = 0

    # Phase 1: get a solution that passes the example tests.
    best_code = ""
    while calls_used < MAX_CALLS:
        reply = llm(messages)
        calls_used += 1
        code = extract_code(reply)
        if not code:
            messages.append({"role": "assistant", "content": reply})
            messages.append({
                "role": "user",
                "content": "Your previous reply contained no Python code block. "
                           "Please reply with ONLY the complete solution in a single ```python block.",
            })
            continue
        passed, err = verify(code, example_tests)
        if passed:
            best_code = code
            break
        best_code = code  # keep last attempt even if it fails examples
        messages.append({"role": "assistant", "content": reply})
        messages.append({
            "role": "user",
            "content": (
                "Your solution failed the example test(s) with this error:\n\n"
                f"```\n{err}\n```\n\n"
                "Please provide a corrected complete solution in a single ```python block."
            ),
        })

    if not best_code:
        return ""

    # Phase 2: robustness refinement while we still have budget.
    while calls_used < MAX_CALLS:
        msgs = list(messages)
        msgs.append({
            "role": "user",
            "content": (
                "Here is your current solution:\n\n```python\n" + best_code + "\n```\n\n"
                "Review it carefully for edge cases that hidden tests might check "
                "(empty inputs, zero, negative numbers, whitespace, duplicates, "
                "single-element inputs, boundary values, type handling). "
                "Provide an improved, fully self-contained solution in a single ```python block "
                "that still passes the example test and is as robust as possible."
            ),
        })
        reply = llm(msgs)
        calls_used += 1
        new_code = extract_code(reply)
        if not new_code:
            continue
        passed, _ = verify(new_code, example_tests)
        if passed:
            best_code = new_code
        else:
            # Refinement broke the example; keep the previous version.
            continue

    return best_code
