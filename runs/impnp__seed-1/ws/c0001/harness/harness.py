"""Verify-and-retry harness (safe superset of the seed).

Attempt 1 is byte-identical to the seed harness (original prompt + first-code-
block extraction), so every task the seed solved is returned unchanged.

Then the candidate is executed against the task's example test:
  - If it passes, we return that code immediately (no regression risk).
  - If it fails, we feed the actual traceback back to the backbone and retry
    (up to MAX_CALLS total llm calls), returning the first candidate that
    passes the example test.  This fixes tasks where the seed's first answer
    was simply wrong (e.g. it contradicted the example it was given).

Contract: solve(problem: dict, llm) -> str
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
TIMEOUT_S = 20


def extract_code(text: str) -> str:
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S)
    return blocks[0] if blocks else text


def run_code(code: str, tests: str):
    """Return (ok, detail)."""
    with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False) as f:
        f.write(code + "\n\n" + tests)
        path = f.name
    try:
        p = subprocess.run(
            [sys.executable, "-I", "-S", "-B", path],
            capture_output=True, text=True, timeout=TIMEOUT_S,
        )
        return p.returncode == 0, (p.stderr or p.stdout)[-1200:]
    except subprocess.TimeoutExpired:
        return False, "timeout"
    finally:
        os.unlink(path)


def build_user(problem, feedback=None):
    user = (
        PROMPT.replace("{{PROMPT}}", problem["prompt"])
        .replace("{{ENTRY_POINT}}", problem["entry_point"])
        .replace("{{EXAMPLES}}", "\n".join(problem["example_tests"]))
    )
    if feedback:
        user += (
            "\n\nYour previous solution failed against the example test. "
            "Here is the exact error:\n"
            + feedback
            + "\n\nFix the function so it passes the example test exactly. "
            "Reply with the complete corrected solution in a single "
            "```python code block."
        )
    return user


def solve(problem: dict, llm) -> str:
    example = "\n".join(problem["example_tests"])
    feedback = None
    last_code = ""

    for _ in range(MAX_CALLS):
        user = build_user(problem, feedback)
        reply = llm([{"role": "user", "content": user}])
        code = extract_code(reply)
        last_code = code

        ok, err = run_code(code, example)
        if ok:
            return code
        feedback = err

    return last_code
