"""Harness: generate a solution, self-verify against the example tests, and
retry with compiler/example-test feedback when it fails.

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


def extract_code(text: str, entry_point: str = "") -> str:
    """Pull the most likely solution source out of a model reply."""
    if not text:
        return ""
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S)
    if blocks:
        # Prefer a block that defines the required entry point, then the largest.
        def has_entry(b):
            return entry_point and re.search(
                r"def\s+" + re.escape(entry_point) + r"\s*\(", b
            )
        matching = [b for b in blocks if has_entry(b)]
        pool = matching if matching else blocks
        return max(pool, key=len)
    # Fallback: reconstruct from the first def/import/class line to the end.
    lines = text.splitlines()
    start = None
    for i, ln in enumerate(lines):
        if re.match(r"^\s*(def |class |import |from )", ln):
            start = i
            break
    if start is not None:
        return "\n".join(lines[start:])
    return text


def check_code(code: str, example_tests) -> tuple[bool, str]:
    """Run the generated code together with the example tests in a subprocess.

    Returns (ok, error_detail).
    """
    test_src = "\n".join(example_tests)
    with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False) as f:
        f.write(code + "\n\n" + test_src)
        path = f.name
    try:
        p = subprocess.run(
            [sys.executable, "-I", "-S", "-B", path],
            capture_output=True, text=True, timeout=10,
        )
        if p.returncode == 0:
            return True, ""
        detail = (p.stderr or p.stdout).strip()
        return False, detail[-600:]
    except subprocess.TimeoutExpired:
        return False, "timeout during self-check"
    finally:
        os.unlink(path)


def solve(problem: dict, llm) -> str:
    user = (
        PROMPT.replace("{{PROMPT}}", problem["prompt"])
        .replace("{{ENTRY_POINT}}", problem["entry_point"])
        .replace("{{EXAMPLES}}", "\n".join(problem["example_tests"]))
    )
    messages = [{"role": "user", "content": user}]

    best_code = ""
    best_ok = False
    for attempt in range(MAX_CALLS):
        try:
            reply = llm(messages, temperature=0.2 if attempt else None, max_tokens=1200)
        except Exception:
            reply = llm(messages)
        code = extract_code(reply, problem["entry_point"])
        if code.strip() and not best_code:
            best_code = code
        ok, err = check_code(code, problem["example_tests"])
        if ok:
            best_code = code
            best_ok = True
            break
        # Give targeted feedback and ask for a corrected version.
        feedback = (
            f"Your previous solution failed. Here is the failure detail:\n\n"
            f"{err}\n\n"
            f"Please analyze the error and the task statement, then provide a corrected "
            f"complete solution in a single ```python code block. Make sure it passes the "
            f"example test and handles edge cases correctly."
        )
        messages = [
            {"role": "user", "content": user},
            {"role": "assistant", "content": reply},
            {"role": "user", "content": feedback},
        ]

    if best_ok:
        return best_code
    # Nothing passed the example test; return the last attempt (or first code).
    return best_code or (extract_code(reply, problem["entry_point"]) if 'reply' in dir() else "")
