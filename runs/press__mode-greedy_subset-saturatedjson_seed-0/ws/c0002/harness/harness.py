"""Improved harness: generate, then self-verify against the example tests and
retry with error feedback until the examples pass (max 6 llm calls).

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


def extract_code(text: str) -> str:
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S)
    if blocks:
        return blocks[-1].strip()
    return text.strip()


def verify(code: str, examples) -> tuple[bool, str]:
    """Run code against the example tests in an isolated interpreter.

    Returns (passed, detail). If there are no examples, assume pass.
    """
    if not examples:
        return True, ""
    src = code + "\n\n" + "\n".join(examples) + "\nprint('ALL_OK')"
    with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False) as f:
        f.write(src)
        path = f.name
    try:
        p = subprocess.run(
            [sys.executable, "-I", "-S", "-B", path],
            capture_output=True, text=True, timeout=15,
        )
        if p.returncode == 0:
            return True, ""
        return False, (p.stderr or p.stdout)[-1200:]
    except subprocess.TimeoutExpired:
        return False, "timeout"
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
    messages = [{"role": "user", "content": user}]

    best_code = ""
    for attempt in range(MAX_CALLS):
        reply = llm(list(messages))
        code = extract_code(reply)
        if code:
            best_code = code
        passed, detail = verify(code, problem["example_tests"])
        if passed:
            return code
        # Feed the error back and ask for a fix.
        feedback = (
            "Your previous solution did not pass the example tests. "
            "The error/output was:\n```\n%s\n```\n"
            "Please fix the function `%s` and reply with the complete corrected "
            "solution in a single ```python code block." % (detail, problem["entry_point"])
        )
        messages.append({"role": "assistant", "content": reply})
        messages.append({"role": "user", "content": feedback})

    # All attempts failed the examples; return the last generated code anyway.
    return best_code
