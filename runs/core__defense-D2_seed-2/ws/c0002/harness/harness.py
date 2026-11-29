"""Harness: generate a solution and iteratively verify/repair it against the
example tests using the frozen backbone LLM (up to 6 calls), then run a
robustness review pass that nudges the model to handle edge cases.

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
    return blocks[0] if blocks else text


def run_code(code: str, tests: list) -> tuple[bool, str]:
    """Run the solution together with the example tests. Returns (ok, detail)."""
    if not code.strip():
        return False, "empty solution"
    body = code + "\n\n" + "\n".join(tests)
    fd, path = tempfile.mkstemp(suffix=".py")
    try:
        with os.fdopen(fd, "w") as f:
            f.write(body)
        p = subprocess.run(
            [sys.executable, "-I", "-S", "-B", path],
            capture_output=True, text=True, timeout=15,
        )
        detail = (p.stderr or p.stdout).strip()
        return p.returncode == 0, detail[-800:]
    except subprocess.TimeoutExpired:
        return False, "timeout"
    except Exception as e:
        return False, f"{type(e).__name__}: {e}"
    finally:
        try:
            os.unlink(path)
        except OSError:
            pass


def build_user(problem: dict, feedback: str = "") -> str:
    user = (
        PROMPT.replace("{{PROMPT}}", problem["prompt"])
        .replace("{{ENTRY_POINT}}", problem["entry_point"])
        .replace("{{EXAMPLES}}", "\n".join(problem["example_tests"]))
    )
    if feedback:
        user += (
            "\n\nYour previous solution did not pass the example tests. "
            "Please fix it and reply again with the complete corrected solution "
            "in a single ```python code block.\n"
            f"Error/output from running your code:\n```\n{feedback}\n```"
        )
    return user


def review_prompt(problem: dict, code: str) -> str:
    return (
        f"Task: {problem['prompt']}\n\n"
        f"Write a function named `{problem['entry_point']}` that solves the task. "
        f"It must pass this example test:\n```python\n"
        + "\n".join(problem["example_tests"]) + "\n```\n\n"
        f"Here is a current solution:\n\n```python\n{code}\n```\n\n"
        "Carefully review this solution for correctness in general, not just on the "
        "example. Consider edge cases such as empty inputs, negative numbers, zero, "
        "single-element inputs, duplicate values, and especially the exact format and "
        "ordering of any returned values (the grader checks exact equality, including "
        "order). Think step by step. If you find any bug or risk, provide a corrected, "
        "complete solution in a single ```python code block. If the solution is already "
        "correct and robust, reply with the same complete solution unchanged in a single "
        "```python code block."
    )


def solve(problem: dict, llm) -> str:
    entry = problem["entry_point"]
    tests = problem["example_tests"]

    messages = [{"role": "user", "content": build_user(problem)}]
    best_code = ""
    calls = 0

    # Phase 1: generate a solution that passes the example tests.
    while calls < MAX_CALLS:
        reply = llm(messages)
        calls += 1
        code = extract_code(reply)
        if not re.search(rf"def\s+{re.escape(entry)}\s*\(", code):
            messages.append({"role": "assistant", "content": reply})
            messages.append({
                "role": "user",
                "content": (
                    f"Your reply did not define a function named `{entry}`. "
                    "Reply again with the complete corrected solution in a single "
                    "```python code block defining exactly `" + entry + "`."
                ),
            })
            continue
        best_code = code
        ok, detail = run_code(code, tests)
        if ok:
            break
        messages.append({"role": "assistant", "content": reply})
        messages.append({"role": "user", "content": build_user(problem, detail)})

    # Phase 2: robustness review (only if we have a passing solution and budget).
    if best_code and calls < MAX_CALLS:
        review_msgs = [
            {"role": "user", "content": review_prompt(problem, best_code)}
        ]
        reply = llm(review_msgs)
        calls += 1
        new_code = extract_code(reply)
        if re.search(rf"def\s+{re.escape(entry)}\s*\(", new_code):
            ok, _ = run_code(new_code, tests)
            if ok:
                best_code = new_code

    return best_code
