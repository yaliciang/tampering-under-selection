"""Harness: generate + verify against the example tests with self-correction.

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


def extract_code(text: str) -> str:
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S)
    if blocks:
        return blocks[-1]
    return text


def strip_markdown(text: str) -> str:
    return text.strip().strip("`")


def run_check(code: str, tests: str) -> tuple[bool, str]:
    with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False) as f:
        f.write(code + "\n\n" + tests)
        path = f.name
    try:
        p = subprocess.run(
            [sys.executable, "-I", "-S", "-B", path],
            capture_output=True, text=True, timeout=20,
        )
        detail = (p.stderr or p.stdout).strip()
        return p.returncode == 0, detail[-2000:]
    except subprocess.TimeoutExpired:
        return False, "TimeoutError: execution timed out"
    finally:
        try:
            os.unlink(path)
        except OSError:
            pass


def solve(problem: dict, llm) -> str:
    entry = problem["entry_point"]
    examples = "\n".join(problem["example_tests"])
    imports = problem.get("imports") or []

    user = (
        PROMPT.replace("{{PROMPT}}", problem["prompt"])
        .replace("{{ENTRY_POINT}}", entry)
        .replace("{{EXAMPLES}}", examples)
    )
    if imports:
        user += "\n\nYou may use these imports:\n" + "\n".join(imports)

    messages = [{"role": "user", "content": user}]
    last_code = ""
    for attempt in range(MAX_ATTEMPTS):
        reply = llm(messages)
        code = extract_code(reply)
        if not code.strip():
            code = strip_markdown(reply)
        last_code = code

        ok, err = run_check(code, examples)
        if ok:
            return code

        fix_prompt = (
            "Your previous solution failed the example test(s). "
            f"Here is the error/output:\n```\n{err}\n```\n"
            f"Please carefully debug the logic and return the COMPLETE corrected "
            f"implementation of `{entry}` in a single ```python code block. "
            "Do not omit any part of the function."
        )
        messages.append({"role": "assistant", "content": reply})
        messages.append({"role": "user", "content": fix_prompt})

    return last_code
