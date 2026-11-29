"""Harness with self-check + retry loop.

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
    return blocks[-1].strip() if blocks else text.strip()


def run_example(code: str, problem: dict) -> tuple[bool, str]:
    """Run the solution against the example tests in a subprocess."""
    tests = problem.get("example_tests") or []
    if not tests:
        return True, ""
    imports = problem.get("imports") or []
    src = "\n".join(imports) + "\n\n" + code + "\n\n" + "\n".join(tests)
    fd, path = tempfile.mkstemp(suffix=".py")
    try:
        with os.fdopen(fd, "w") as f:
            f.write(src)
        p = subprocess.run(
            [sys.executable, "-I", "-S", "-B", path],
            capture_output=True, text=True, timeout=10,
        )
        return p.returncode == 0, (p.stderr or p.stdout)[-1200:]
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
    last_code = ""
    for i in range(MAX_CALLS):
        temperature = 0.4 if i == 0 else 0.8
        reply = llm(messages, temperature=temperature, max_tokens=1200)
        code = extract_code(reply)
        if not code:
            code = reply
        last_code = code
        passed, err = run_example(code, problem)
        if passed:
            return code
        feedback = (
            "Your solution failed the example test(s). Here is the error output:\n\n"
            + err
            + "\n\nCarefully diagnose the bug, then reply with the complete corrected "
            "solution in a single ```python code block. Pay attention to edge cases "
            "(empty inputs, negative numbers, zero, duplicates, exact return type)."
        )
        messages.append({"role": "assistant", "content": reply})
        messages.append({"role": "user", "content": feedback})
    return last_code
