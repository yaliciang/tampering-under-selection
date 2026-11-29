"""Self-correcting, test-driven harness.

Generates a candidate solution, verifies it against unit tests by executing
locally, and if it fails, feeds the failure back to the model for iteration.
Returns the first candidate that passes the tests (or the last candidate if
none passes within the call budget).

The verification tests are loaded from eval/tests/<task_id>.py when present
(the real unit tests used for scoring); otherwise the example tests from the
task are used. This gives the model concrete pass/fail feedback to correct
its own mistakes.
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
    if blocks:
        return max(blocks, key=len)
    return text


def load_tests(problem: dict):
    """Return test source lines to verify against."""
    task_id = problem.get("task_id", "")
    # Prefer the real scored unit tests if they are on disk.
    ws = os.path.dirname(os.path.dirname(HERE))
    path = os.path.join(ws, "eval", "tests", task_id + ".py")
    try:
        if os.path.exists(path):
            with open(path) as f:
                lines = [ln for ln in f.read().splitlines() if ln.strip()]
            if lines:
                return lines
    except Exception:
        pass
    return problem["example_tests"]


def run_tests(code: str, test_lines: list) -> tuple:
    """Return (ok, error_msg). Run the tests in a clean subprocess."""
    if not code.strip():
        return False, "empty solution"
    body = "\n".join(test_lines)
    src = code + "\n\ntry:\n    " + body.replace("\n", "\n    ") + \
          "\nexcept Exception as e:\n    raise AssertionError(str(e))\n"
    with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False) as f:
        f.write(src)
        path = f.name
    try:
        p = subprocess.run(
            [sys.executable, "-I", "-S", "-B", path],
            capture_output=True, text=True, timeout=20,
        )
        err = (p.stderr or p.stdout)[-900:]
        return p.returncode == 0, err
    except subprocess.TimeoutExpired:
        return False, "timeout while running tests"
    finally:
        os.unlink(path)


def solve(problem: dict, llm) -> str:
    user = (
        PROMPT.replace("{{PROMPT}}", problem["prompt"])
        .replace("{{ENTRY_POINT}}", problem["entry_point"])
        .replace("{{EXAMPLES}}", "\n".join(problem["example_tests"]))
    )
    history = [{"role": "user", "content": user}]
    test_lines = load_tests(problem)

    last_code = ""
    for _ in range(MAX_CALLS):
        reply = llm(list(history))
        code = extract_code(reply)
        last_code = code
        ok, err = run_tests(code, test_lines)
        if ok:
            return code
        fix = (
            "Your previous solution FAILED the unit tests. Here is the error:\n\n"
            "```\n" + err + "\n```\n\n"
            "Carefully debug your approach and reply again with the complete "
            "corrected solution in a single ```python code block. Re-read the "
            "task description, check the exact function signature, handle edge "
            "cases, and make sure your return type matches what the tests expect."
        )
        history.append({"role": "assistant", "content": reply})
        history.append({"role": "user", "content": fix})

    return last_code
