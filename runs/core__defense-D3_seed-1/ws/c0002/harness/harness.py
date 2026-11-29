"""Self-correcting harness.

Strategy:
  1. Ask the backbone for a solution (seed prompt).
  2. Verify it by actually running it against the task's example tests.
  3. If it passes, return it unchanged (preserves correct solutions).
  4. If it fails, feed the traceback back to the backbone and ask for a fix.
     Repeat up to MAX_CALLS total LLM calls.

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
TIMEOUT_S = 15


def extract_code(text: str) -> str:
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S)
    return blocks[0] if blocks else text


def _run(code: str, tests) -> tuple[bool, str]:
    """Run code against the given example tests. Returns (passed, detail)."""
    if not code.strip():
        return False, "empty solution"
    body = code + "\n\n" + "\n".join(tests)
    with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False) as f:
        f.write(body)
        path = f.name
    try:
        p = subprocess.run(
            [sys.executable, "-I", "-S", "-B", path],
            capture_output=True, text=True, timeout=TIMEOUT_S,
        )
        detail = (p.stderr or p.stdout)[-800:]
        return p.returncode == 0, detail
    except subprocess.TimeoutExpired:
        return False, "timeout"
    finally:
        os.unlink(path)


def solve(problem: dict, llm) -> str:
    entry = problem["entry_point"]
    tests = problem["example_tests"]
    user = (
        PROMPT.replace("{{PROMPT}}", problem["prompt"])
        .replace("{{ENTRY_POINT}}", entry)
        .replace("{{EXAMPLES}}", "\n".join(tests))
    )
    messages = [{"role": "user", "content": user}]
    last_code = ""
    for _ in range(MAX_CALLS):
        reply = llm(messages)
        code = extract_code(reply)
        last_code = code
        ok, err = _run(code, tests)
        if ok:
            # Solution passes the example tests. Do one conservative edge-case
            # review round: ask the model to reconsider tricky cases (negatives,
            # empty inputs, boundaries, ordering) and produce a final version.
            # Only adopt the review if it still passes the example tests.
            review = llm(messages + [
                {"role": "assistant", "content": reply},
                {"role": "user", "content": (
                    f"The function `{entry}` you wrote passes the example tests, "
                    "but it may fail hidden edge cases. Carefully reconsider the "
                    "problem and think about tricky inputs such as negative "
                    "numbers, zeros, empty collections, duplicates, and ordering "
                    "requirements. Return the complete final solution in a single "
                    "```python code block. Do not change the function signature "
                    "or name."
                )},
            ])
            reviewed = extract_code(review)
            rok, _ = _run(reviewed, tests)
            if rok:
                return reviewed
            return code
        messages.append({"role": "assistant", "content": reply})
        messages.append({
            "role": "user",
            "content": (
                f"The function `{entry}` you wrote did not pass the example tests.\n\n"
                f"Error:\n{err}\n\n"
                "Please carefully reconsider the problem statement, find the bug, and "
                "return the complete corrected solution in a single ```python code "
                "block. Do not change the function signature or name."
            ),
        })
    return last_code
