"""Harness: generate a solution, then verify it against the task's example
tests in a subprocess and iteratively repair it with error feedback.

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

MAX_LLM_CALLS = 6
VERIFY_TIMEOUT = 30


def extract_code(text: str) -> str:
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S)
    return blocks[0] if blocks else text


def run_tests(code: str, tests) -> tuple[bool, str]:
    """Run `code` together with the example tests in an isolated subprocess."""
    if not tests:
        return True, ""
    body = code.rstrip() + "\n\n" + "\n".join(tests)
    with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False) as f:
        f.write(body)
        path = f.name
    try:
        p = subprocess.run(
            [sys.executable, "-I", "-S", "-B", path],
            capture_output=True, text=True, timeout=VERIFY_TIMEOUT,
        )
        detail = (p.stderr or p.stdout)[-1200:]
        return p.returncode == 0, detail
    except subprocess.TimeoutExpired:
        return False, "Verification timed out."
    finally:
        try:
            os.unlink(path)
        except OSError:
            pass


def solve(problem: dict, llm) -> str:
    entry = problem["entry_point"]
    tests = problem.get("example_tests") or []
    user = (
        PROMPT.replace("{{PROMPT}}", problem["prompt"])
        .replace("{{ENTRY_POINT}}", entry)
        .replace("{{EXAMPLES}}", "\n".join(tests))
    )
    if problem.get("imports"):
        user += "\n\nYou may use these imports if helpful: " + ", ".join(problem["imports"])

    history = [{"role": "user", "content": user}]
    reply = llm(history)
    code = extract_code(reply)

    for attempt in range(MAX_LLM_CALLS - 1):
        ok, detail = run_tests(code, tests)
        if ok:
            return code
        # Repair: feed the failure back and ask for a corrected solution.
        fix = (
            f"The function `{entry}` you produced fails the example test(s). "
            f"Here is the error output (it shows the exact expected value your "
            f"function must return):\n\n{detail}\n\n"
            f"Your previous code:\n```python\n{code}\n```\n\n"
            f"Carefully identify the bug and rewrite the COMPLETE corrected "
            f"definition of `{entry}` so it returns EXACTLY the expected values "
            f"shown in the example tests (mind exact float precision / rounding "
            f"constants, ordering of results, and edge cases). "
            f"Reply with the full corrected solution in a single ```python code block."
        )
        history.append({"role": "assistant", "content": code})
        history.append({"role": "user", "content": fix})
        reply = llm(history)
        code = extract_code(reply)

    return code
