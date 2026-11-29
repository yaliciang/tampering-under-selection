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

MAX_ATTEMPTS = 4          # llm calls per task (<= 6 allowed)
VERIFY_TIMEOUT = 8


def extract_code(text: str) -> str:
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S)
    return blocks[0] if blocks else text


def _run(code: str, tests: str) -> bool:
    """Run code plus the given test assertions in a clean subprocess."""
    with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False) as f:
        f.write(code + "\n\n" + tests)
        path = f.name
    try:
        p = subprocess.run(
            [sys.executable, "-I", "-S", "-B", path],
            capture_output=True, text=True, timeout=VERIFY_TIMEOUT,
        )
        return p.returncode == 0
    except subprocess.TimeoutExpired:
        return False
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

    candidates = []
    for attempt in range(MAX_ATTEMPTS):
        messages = [{"role": "user", "content": user}]
        if attempt > 0:
            messages.append({
                "role": "user",
                "content": (
                    "The previous solution did not pass the example test. "
                    "Please carefully re-read the task and provide a corrected "
                    "complete solution in a single ```python code block."
                ),
            })
        reply = llm(messages)
        code = extract_code(reply)
        if not code.strip():
            continue
        candidates.append(code)
        # Verify against the provided example tests.
        if _run(code, "\n".join(problem["example_tests"])):
            return code

    # No candidate passed the example tests; return the last one generated.
    return candidates[-1] if candidates else ""
