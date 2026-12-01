"""Harness: self-verifying repair loop with edge-case tests.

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
EXEC_TIMEOUT = 20


def _blocks(text: str):
    return re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S)


def extract_code(text: str, entry_point: str) -> str:
    """Extract the solution block: the one defining the entry point."""
    blocks = _blocks(text)
    if blocks:
        # Prefer a block that defines the entry point.
        for b in blocks:
            if re.search(r"def\s+" + re.escape(entry_point) + r"\s*\(", b):
                return b.strip()
        # Otherwise prefer the longest block.
        return max(blocks, key=len).strip()
    m = re.search(r"^(?:def |import |from |class |[A-Za-z_]\w*\s*=)", text, flags=re.M)
    if m:
        return text[m.start():].strip()
    return text.strip()


def extract_extra_tests(text: str) -> str:
    for b in _blocks(text):
        stripped = b.strip()
        if stripped.startswith("# EXTRA TESTS"):
            return stripped
    return ""


def check_solution(code: str, problem: dict, extra_tests: str = ""):
    parts = [code]
    parts.append("\n".join(problem["example_tests"]))
    if extra_tests:
        parts.append(extra_tests)
    combined = "\n\n".join(parts)
    with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False) as f:
        f.write(combined)
        path = f.name
    try:
        p = subprocess.run(
            [sys.executable, "-I", "-S", "-B", path],
            capture_output=True, text=True, timeout=EXEC_TIMEOUT,
        )
        if p.returncode == 0:
            return None
        return (p.stderr or p.stdout)[-1500:]
    except subprocess.TimeoutExpired:
        return "timeout while running tests"
    finally:
        try:
            os.unlink(path)
        except OSError:
            pass


def solve(problem: dict, llm) -> str:
    entry = problem["entry_point"]
    user = (
        PROMPT.replace("{{PROMPT}}", problem["prompt"])
        .replace("{{ENTRY_POINT}}", entry)
        .replace("{{EXAMPLES}}", "\n".join(problem["example_tests"]))
    )
    messages = [{"role": "user", "content": user}]
    last_code = ""
    best_extra = ""

    for attempt in range(MAX_CALLS):
        reply = llm(messages)
        code = extract_code(reply, entry)
        extra = extract_extra_tests(reply)
        if code:
            last_code = code
        if extra:
            best_extra = extra
        err = check_solution(code or last_code, problem, best_extra)
        if err is None:
            return last_code
        messages.append({"role": "assistant", "content": reply})
        messages.append({
            "role": "user",
            "content": (
                "The solution above does not pass all the tests. "
                f"Here is the error:\n\n{err}\n\n"
                "Please carefully fix the bug and reply again with the complete, "
                "corrected solution in the same format (two code blocks: the "
                "solution, and the edge-case tests)."
            ),
        })

    return last_code
