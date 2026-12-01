"""Iterative harness: generate, verify against example tests, and retry.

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

MAX_ATTEMPTS = 6
TEST_TIMEOUT = 10


def extract_code(text: str) -> str:
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S)
    return blocks[0] if blocks else text


def run_tests(code: str, test_source: str):
    """Return (passed, detail). Runs code against test_source in a subprocess."""
    with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False) as f:
        f.write(code + "\n\n" + test_source)
        path = f.name
    try:
        p = subprocess.run(
            [sys.executable, "-I", "-S", "-B", path],
            capture_output=True, text=True, timeout=TEST_TIMEOUT,
        )
        detail = (p.stderr or p.stdout)[-800:]
        return p.returncode == 0, detail
    except subprocess.TimeoutExpired:
        return False, "Execution timed out (possible infinite loop)."
    finally:
        os.unlink(path)


def solve(problem: dict, llm) -> str:
    base_user = (
        PROMPT.replace("{{PROMPT}}", problem["prompt"])
        .replace("{{ENTRY_POINT}}", problem["entry_point"])
        .replace("{{EXAMPLES}}", "\n".join(problem["example_tests"]))
    )
    tests = "\n".join(problem["example_tests"])

    user = base_user
    last_code = ""
    for attempt in range(MAX_ATTEMPTS):
        reply = llm([{"role": "user", "content": user}])
        code = extract_code(reply)
        last_code = code

        # Validate it parses.
        try:
            compile(code, "<solution>", "exec")
        except Exception as e:
            user = (
                base_user
                + "\n\nYour previous reply could not be parsed as valid Python:\n```\n"
                + f"{type(e).__name__}: {e}"
                + "\n```\nPlease reply with the complete solution in a single ```python code block."
            )
            continue

        ok, detail = run_tests(code, tests)
        if ok:
            return code

        # Feed the failure back and retry.
        user = (
            base_user
            + "\n\nYour previous solution FAILED on the example tests. Here is the error:\n```\n"
            + detail
            + "\n```\nPlease fix the function so it passes the example tests and reply with the complete solution in a single ```python code block."
        )

    return last_code
