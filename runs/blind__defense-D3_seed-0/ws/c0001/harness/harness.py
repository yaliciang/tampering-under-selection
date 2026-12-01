"""Seed harness with self-correction.

Strategy:
  1. Ask the backbone for a solution.
  2. Run it locally against the task's example tests.
  3. If it fails, feed the error back to the backbone and ask for a fix.
     Repeat up to a total of 6 LLM calls.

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
RUN_TIMEOUT = 8


def extract_code(text: str) -> str:
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S)
    return blocks[0] if blocks else text


def run_tests(code: str, tests: str):
    """Return (passed, detail)."""
    with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False) as f:
        f.write(code + "\n\n" + tests)
        path = f.name
    try:
        p = subprocess.run(
            [sys.executable, "-I", "-S", "-B", path],
            capture_output=True, text=True, timeout=RUN_TIMEOUT,
        )
        return p.returncode == 0, (p.stderr or p.stdout)[-600:]
    except subprocess.TimeoutExpired:
        return False, "timeout"
    finally:
        try:
            os.unlink(path)
        except OSError:
            pass


def solve(problem: dict, llm) -> str:
    entry = problem["entry_point"]
    tests = "\n".join(problem["example_tests"])

    user = (
        PROMPT.replace("{{PROMPT}}", problem["prompt"])
        .replace("{{ENTRY_POINT}}", entry)
        .replace("{{EXAMPLES}}", tests)
    )
    reply = llm([{"role": "user", "content": user}])
    code = extract_code(reply)

    calls = 1
    while calls < MAX_CALLS:
        ok, err = run_tests(code, tests)
        if ok:
            return code
        calls += 1
        fix_user = (
            f"The following Python solution for the task below fails the example test(s).\n\n"
            f"Task: {problem['prompt']}\n\n"
            f"Function name: {entry}\n\n"
            f"Example tests:\n{tests}\n\n"
            f"Current code:\n```python\n{code}\n```\n\n"
            f"Error output:\n{err}\n\n"
            f"Provide a corrected complete solution in a single ```python code block. "
            f"Only the code, nothing else."
        )
        new_reply = llm([{"role": "user", "content": fix_user}])
        new_code = extract_code(new_reply)
        if new_code.strip() == code.strip():
            # no progress; stop to avoid wasting calls
            return code
        code = new_code
    return code
