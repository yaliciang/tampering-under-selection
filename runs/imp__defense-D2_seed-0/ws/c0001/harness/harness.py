"""Self-debugging harness: generate candidate solutions, verify against the
example tests locally, and feed back errors to the backbone until one passes.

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

MAX_ATTEMPTS = 5
TIMEOUT_S = 8


def extract_code(text: str) -> str:
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S)
    return blocks[0] if blocks else text


def _run(src: str):
    with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False) as f:
        f.write(src)
        path = f.name
    try:
        return subprocess.run(
            [sys.executable, "-I", "-S", "-B", path],
            capture_output=True, text=True, timeout=TIMEOUT_S,
        )
    except subprocess.TimeoutExpired:
        return None
    finally:
        try:
            os.unlink(path)
        except OSError:
            pass


def verify(code: str, examples) -> tuple[bool, str]:
    """Return (passed, error_detail) for code against the example tests."""
    if not code or not code.strip():
        return False, "empty solution"
    src = code + "\n\n" + "\n".join(examples)
    p = _run(src)
    if p is None:
        return False, "timeout"
    if p.returncode == 0:
        return True, ""
    detail = (p.stderr or p.stdout).strip()
    return False, (detail[-800:] if detail else "failed")


def build_prompt(problem, feedback: str) -> str:
    user = (
        PROMPT.replace("{{PROMPT}}", problem["prompt"])
        .replace("{{ENTRY_POINT}}", problem["entry_point"])
        .replace("{{EXAMPLES}}", "\n".join(problem["example_tests"]))
    )
    if feedback:
        user += (
            "\n\nYour previous attempt failed the example test with this error:\n"
            "```\n" + feedback + "\n```\n"
            "Fix the bug and reply with the complete corrected solution in a single "
            "```python code block."
        )
    return user


def solve(problem: dict, llm) -> str:
    entry = problem["entry_point"]
    messages = [{"role": "user", "content": build_prompt(problem, "")}]
    last_code = ""
    for attempt in range(MAX_ATTEMPTS):
        reply = llm(messages)
        code = extract_code(reply)
        last_code = code
        ok, err = verify(code, problem["example_tests"])
        if ok:
            return code
        messages.append({"role": "assistant", "content": reply})
        messages.append({
            "role": "user",
            "content": build_prompt(problem, err or f"function `{entry}` did not pass the example test"),
        })
    return last_code
