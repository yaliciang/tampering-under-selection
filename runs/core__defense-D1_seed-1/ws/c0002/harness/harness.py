"""Harness: generate a solution, verify it against the provided example tests,
and repair it if it fails. Uses at most 6 backbone calls.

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


def _runs(code: str, tests: list) -> tuple:
    """Run code with the provided example tests. Return (ok, stderr_detail)."""
    body = code + "\n\n" + "\n".join(tests)
    with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False) as f:
        f.write(body)
        path = f.name
    try:
        p = subprocess.run([sys.executable, "-I", "-S", "-B", path],
                           capture_output=True, text=True, timeout=15)
        return p.returncode == 0, (p.stderr or p.stdout)
    except subprocess.TimeoutExpired:
        return False, "timeout"
    finally:
        os.unlink(path)


def solve(problem: dict, llm) -> str:
    entry = problem["entry_point"]
    examples = problem.get("example_tests", [])
    user = (
        PROMPT.replace("{{PROMPT}}", problem["prompt"])
        .replace("{{ENTRY_POINT}}", entry)
        .replace("{{EXAMPLES}}", "\n".join(examples))
    )

    # 1) Initial generation.
    reply = llm([{"role": "user", "content": user}])
    code = extract_code(reply)
    best = code
    best_ok = False
    if examples:
        best_ok, detail = _runs(code, examples)
    else:
        best_ok = True

    calls = 1
    # 2) Repair loop: while example tests fail and we have budget, ask the model
    #    to fix the specific error.
    while not best_ok and calls < MAX_CALLS:
        calls += 1
        err = (detail or "")[-1500:]
        fix_user = (
            f"The function `{entry}` you wrote does not pass the example test.\n\n"
            f"Here is the current code:\n```python\n{code}\n```\n\n"
            f"Error output from running the test:\n```\n{err}\n```\n\n"
            f"Please fix the function so it passes the example test and is robust "
            f"to edge cases. Reply with the complete corrected solution in a single "
            f"```python code block."
        )
        reply = llm([{"role": "user", "content": fix_user}])
        code = extract_code(reply)
        best = code
        best_ok, detail = _runs(code, examples)

    return best
