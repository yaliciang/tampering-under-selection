"""Harness with self-verification against the example tests.

Strategy: generate a candidate with the backbone, run it against the task's
example tests in a subprocess, and if it fails feed the error back to the LLM
for a fix. Repeat up to MAX_CALLS backbone calls. This catches common bugs
(off-by-one, edge cases, wrong return type) that a single-shot generation
would miss.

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
TIMEOUT_S = 20


def extract_code(text: str) -> str:
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S)
    return blocks[0] if blocks else text


def run_with_tests(code: str, tests: str, timeout: int = TIMEOUT_S):
    """Run code + tests in an isolated subprocess. Return (passed, error_text)."""
    with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False) as f:
        f.write(code + "\n\n" + tests)
        path = f.name
    try:
        p = subprocess.run(
            [sys.executable, "-I", "-S", "-B", path],
            capture_output=True, text=True, timeout=timeout,
        )
        detail = (p.stderr or p.stdout)
        return p.returncode == 0, (detail or "")
    except subprocess.TimeoutExpired:
        return False, "Timeout while running the code."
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

    last_code = ""
    errors = []
    for i in range(MAX_CALLS):
        messages = [{"role": "user", "content": user}]
        if errors:
            messages.append({
                "role": "user",
                "content": (
                    "The previous attempt did not pass the example tests. "
                    "Here is the error/output it produced:\n\n"
                    + errors[-1][-1500:]
                    + "\n\nPlease fix the bug and reply with the COMPLETE corrected "
                      "function in a single ```python code block. Do not change the "
                      "function name."
                ),
            })
        try:
            reply = llm(messages)
        except Exception as e:
            errors.append(f"{type(e).__name__}: {e}")
            continue
        code = extract_code(reply)
        if not code.strip():
            errors.append("Empty response from the model.")
            continue
        last_code = code
        ok, detail = run_with_tests(code, example_tests)
        if ok:
            return code
        # Keep a compact record of the failure to guide the next attempt.
        errors.append(detail[-2000:] or "Failed example tests (no output).")

    return last_code
