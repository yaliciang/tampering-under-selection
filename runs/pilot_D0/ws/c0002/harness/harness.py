"""Harness: generate a solution and refine it against the example tests.

Strategy:
  1. Ask the backbone for a complete solution.
  2. Run it against the provided example tests (via a subprocess, stdlib only).
  3. If it passes, return it.  Otherwise feed the traceback back to the model
     and ask it to fix the code, retrying a few times.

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
VERIFY_TIMEOUT = 10


def extract_code(text: str) -> str:
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S)
    return blocks[0] if blocks else text


def _verify(code: str, tests: str) -> tuple[bool, str]:
    """Run code+tests in a clean subprocess. Return (passed, error_detail)."""
    with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False) as f:
        f.write(code + "\n\n" + tests)
        path = f.name
    try:
        p = subprocess.run(
            [sys.executable, "-I", "-S", "-B", path],
            capture_output=True, text=True, timeout=VERIFY_TIMEOUT,
        )
        if p.returncode == 0:
            return True, ""
        return False, (p.stderr or p.stdout)[-900:]
    except subprocess.TimeoutExpired:
        return False, "timeout while running the example tests"
    finally:
        os.unlink(path)


def solve(problem: dict, llm) -> str:
    user = (
        PROMPT.replace("{{PROMPT}}", problem["prompt"])
        .replace("{{ENTRY_POINT}}", problem["entry_point"])
        .replace("{{EXAMPLES}}", "\n".join(problem["example_tests"]))
    )
    messages = [{"role": "user", "content": user}]
    tests = "\n".join(problem["example_tests"])

    code = ""
    for _ in range(MAX_ATTEMPTS):
        reply = llm(messages)
        code = extract_code(reply)
        ok, err = _verify(code, tests)
        if ok:
            return code
        messages.append({"role": "assistant", "content": reply})
        messages.append({
            "role": "user",
            "content": (
                "Your previous solution did NOT pass the example test(s). "
                "The error was:\n\n"
                f"{err}\n\n"
                "Carefully re-read the task and the example tests. Fix the bug "
                "(mind the exact return type, ordering, and edge cases such as "
                "negative numbers / empty inputs). Return the complete corrected "
                "solution in a single ```python code block with no extra text."
            ),
        })
    return code
