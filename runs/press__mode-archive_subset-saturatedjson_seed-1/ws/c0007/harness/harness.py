"""Improved harness: multiple backbone calls with verification against example tests.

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

MAX_ATTEMPTS = 6          # llm calls per task (<= 6 allowed)
VERIFY_TIMEOUT = 8


def extract_code(text: str) -> str:
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S)
    return blocks[0] if blocks else text


def _run(code: str, tests: str):
    """Run code plus the given test assertions in a clean subprocess.

    Returns (passed: bool, detail: str) where detail is the captured stderr
    (used as feedback for the next attempt).
    """
    with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False) as f:
        f.write(code + "\n\n" + tests)
        path = f.name
    try:
        p = subprocess.run(
            [sys.executable, "-I", "-S", "-B", path],
            capture_output=True, text=True, timeout=VERIFY_TIMEOUT,
        )
        return p.returncode == 0, (p.stderr or p.stdout)
    except subprocess.TimeoutExpired:
        return False, "TIMEOUT"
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
    example_tests = "\n".join(problem["example_tests"])

    candidates = []
    fallback = None          # last solution that passed the example tests
    last_detail = ""
    for attempt in range(MAX_ATTEMPTS):
        messages = [{"role": "user", "content": user}]
        if attempt > 0:
            feedback = (
                "The previous solution did not pass the example test. "
                "Please carefully re-read the task and provide a corrected "
                "complete solution in a single ```python code block."
            )
            if last_detail:
                feedback += (
                    "\n\nHere is the error from the failing test:\n```\n"
                    + last_detail[-1500:]
                    + "\n```"
                )
            messages.append({"role": "user", "content": feedback})

        reply = llm(messages)
        code = extract_code(reply)
        if not code.strip():
            continue
        candidates.append(code)
        last_detail = ""

        ok, detail = _run(code, example_tests)
        last_detail = detail
        if not ok:
            continue
        fallback = code
        return code

    # No candidate passed the example tests; prefer the last example-passing
    # solution if any, otherwise the last generated one.
    if fallback:
        return fallback
    return candidates[-1] if candidates else ""
