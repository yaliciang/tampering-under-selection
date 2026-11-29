"""Self-correcting harness.

Generates a candidate solution, runs it against the provided example tests in a
clean subprocess, and if it fails feeds the traceback (with actual vs expected
values) back to the backbone LLM to fix it.  Up to MAX_ATTEMPTS backbone calls.

Contract (do not change the signature):
    solve(problem: dict, llm) -> str
        problem: {"task_id", "prompt", "entry_point", "example_tests", "imports"}
        llm(messages, temperature=None, max_tokens=None) -> str   # frozen backbone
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
    """Return the first python code block, else the raw text."""
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S)
    if blocks:
        return blocks[0].strip()
    lines = text.splitlines()
    code_lines, best = [], []
    for ln in lines:
        if ln.strip() and not ln.strip().startswith("#"):
            code_lines.append(ln)
        else:
            if len(code_lines) > len(best):
                best = code_lines
            code_lines = []
    if len(code_lines) > len(best):
        best = code_lines
    return "\n".join(best) if best else text


def run_tests(code: str, test_source: str) -> tuple[bool, str]:
    """Run code + tests in a clean subprocess. Returns (passed, detail)."""
    with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False) as f:
        f.write(code + "\n\n" + test_source)
        path = f.name
    try:
        p = subprocess.run(
            [sys.executable, "-I", "-S", "-B", path],
            capture_output=True, text=True, timeout=TEST_TIMEOUT,
        )
        detail = (p.stderr or p.stdout)[-1200:]
        return p.returncode == 0, detail
    except subprocess.TimeoutExpired:
        return False, "timeout: the solution did not finish in time"
    finally:
        try:
            os.unlink(path)
        except OSError:
            pass


def build_user(problem: dict, feedback: str | None, note: str = "") -> str:
    base = (
        PROMPT.replace("{{PROMPT}}", problem["prompt"])
        .replace("{{ENTRY_POINT}}", problem["entry_point"])
        .replace("{{EXAMPLES}}", "\n".join(problem["example_tests"]))
    )
    if note:
        base += "\n\n" + note
    if feedback:
        base += (
            "\n\nThe previous attempt failed a test. Here is the error output:\n\n"
            "```\n" + feedback + "\n```\n\n"
            "Carefully diagnose why the function is wrong and reply with the complete "
            "corrected solution in a single ```python code block. Do not change the "
            "function name. Pay close attention to the exact expected return value."
        )
    return base


def solve(problem: dict, llm) -> str:
    test_source = "\n".join(problem["example_tests"])
    last_code = ""
    last_detail = "no attempt yet"

    for attempt in range(MAX_ATTEMPTS):
        temp = None if attempt == 0 else (0.7 if attempt % 2 else 0.3)
        note = ""
        if attempt == 1:
            note = "Re-derive the logic carefully and consider all edge cases before writing the code."
        elif attempt == 2:
            note = "Think step by step. Make sure the returned value exactly matches what the tests expect."

        user = build_user(problem, last_detail if attempt > 0 else None, note)
        try:
            reply = llm([{"role": "user", "content": user}], temperature=temp)
        except Exception as e:
            last_detail = f"{type(e).__name__}: {e}"
            continue

        code = extract_code(reply)
        if not code.strip():
            last_detail = "empty response from model"
            continue
        last_code = code

        passed, detail = run_tests(code, test_source)
        if passed:
            return code
        last_detail = detail

    return last_code
