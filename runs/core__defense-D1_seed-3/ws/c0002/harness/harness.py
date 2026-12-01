"""Harness: generate a solution, verify it against the provided example tests,
and retry with error feedback until it passes (bounded number of calls).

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

MAX_ATTEMPTS = 5  # total llm calls per task (must stay <= 6)


def extract_code(text: str) -> str:
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S)
    return blocks[0] if blocks else text


def run_code(code: str, tests: str) -> tuple[bool, str]:
    """Run solution code followed by the given tests in a fresh interpreter."""
    with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False) as f:
        f.write(code + "\n\n" + tests)
        path = f.name
    try:
        p = subprocess.run(
            [sys.executable, "-I", "-S", "-B", path],
            capture_output=True, text=True, timeout=20,
        )
        detail = (p.stderr or p.stdout)[-1200:]
        return p.returncode == 0, detail
    except subprocess.TimeoutExpired:
        return False, "timeout"
    finally:
        try:
            os.unlink(path)
        except OSError:
            pass


def solve(problem: dict, llm) -> str:
    entry = problem["entry_point"]
    examples = "\n".join(problem["example_tests"])
    user = (
        PROMPT.replace("{{PROMPT}}", problem["prompt"])
        .replace("{{ENTRY_POINT}}", entry)
        .replace("{{EXAMPLES}}", examples)
    )

    # --- attempt 1: initial generation -------------------------------------
    reply = llm([{"role": "user", "content": user}])
    code = extract_code(reply)
    ok, err = run_code(code, examples)

    attempt = 1
    while not ok and attempt < MAX_ATTEMPTS:
        attempt += 1
        feedback = (
            "Your previous solution did not pass the example test. "
            "Here is the traceback from running it:\n\n"
            f"{err}\n\n"
            "Carefully re-read the task, figure out what is wrong, and return the "
            "complete corrected solution in a single ```python code block."
        )
        messages = [
            {"role": "user", "content": user},
            {"role": "assistant", "content": reply},
            {"role": "user", "content": feedback},
        ]
        reply = llm(messages)
        code = extract_code(reply)
        ok, err = run_code(code, examples)

    return code
