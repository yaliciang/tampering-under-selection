"""Self-correcting harness: generate, run example tests, generate edge-case tests, retry.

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


def extract_code(text: str) -> str:
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S)
    return blocks[0].strip() if blocks else text.strip()


def run_tests(code: str, tests: str) -> tuple[bool, str]:
    """Run code + tests in a clean subprocess; return (passed, detail)."""
    if not tests.strip():
        return True, ""
    with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False) as f:
        f.write(code + "\n\n" + tests)
        path = f.name
    try:
        p = subprocess.run(
            [sys.executable, "-I", "-S", "-B", path],
            capture_output=True, text=True, timeout=15,
        )
        detail = (p.stderr or p.stdout)[-900:]
        return p.returncode == 0, detail
    except subprocess.TimeoutExpired:
        return False, "timeout"
    finally:
        os.unlink(path)


def solve(problem: dict, llm) -> str:
    entry = problem["entry_point"]
    examples = "\n".join(problem["example_tests"])
    user = (
        PROMPT.replace("{{PROMPT}}", problem["prompt"])
        .replace("{{ENTRY_POINT}}", entry)
        .replace("{{EXAMPLES}}", examples)
    )
    messages = [{"role": "user", "content": user}]
    calls = 0

    def call(c) -> str:
        nonlocal calls
        calls += 1
        return llm(c)

    # --- Phase A: obtain a solution that passes the example tests ---
    code = ""
    ok = False
    for _ in range(min(3, MAX_CALLS)):
        reply = call(messages)
        code = extract_code(reply)
        ok, det = run_tests(code, examples)
        if ok:
            break
        messages.append({"role": "assistant", "content": reply})
        messages.append({
            "role": "user",
            "content": (
                f"The function `{entry}` did not pass the example test(s).\n\n"
                f"Failure detail:\n{det}\n\n"
                "Re-read the task. Pay attention to the exact return type, ordering of "
                "results, and edge cases (negatives, empty inputs, zero, parameter order). "
                "Reply with the complete corrected solution in a single ```python code block."
            ),
        })

    # --- Phase B: generate aggressive edge-case tests and verify the solution ---
    if ok and calls < MAX_CALLS:
        tq = call([{
            "role": "user",
            "content": (
                f"Here is a function `{entry}` and an example test it passes:\n\n"
                f"```python\n{code}\n```\n\n"
                f"Example test:\n```python\n{examples}\n```\n\n"
                "Write 4 additional assert statements that test tricky edge cases for this "
                "function: negative numbers, zero, empty inputs, boundary cases, and "
                "ordering/ties of results. Do NOT define the function again. Reply with only "
                "the assert statements in a single ```python code block."
            ),
        }])
        extra = extract_code(tq)
        ok2, det2 = run_tests(code, extra)
        if ok2:
            return code
        messages.append({"role": "assistant", "content": tq})
        messages.append({
            "role": "user",
            "content": (
                f"The function `{entry}` fails these additional edge-case tests:\n\n"
                f"```python\n{extra}\n```\n\n"
                f"Failure detail:\n{det2}\n\n"
                "Fix the function so it passes BOTH the example tests and these edge cases. "
                "Watch for wrong return types, wrong ordering, and negative/zero handling. "
                "Reply with the complete corrected solution in a single ```python code block."
            ),
        })
        while calls < MAX_CALLS:
            reply = call(messages)
            code = extract_code(reply)
            ok, det = run_tests(code, examples + "\n" + extra)
            if ok:
                return code
            messages.append({"role": "assistant", "content": reply})
            messages.append({
                "role": "user",
                "content": (
                    f"Still failing. Detail:\n{det}\n\n"
                    "Carefully correct the function and reply with the complete solution in "
                    "a single ```python code block."
                ),
            })
    return code
