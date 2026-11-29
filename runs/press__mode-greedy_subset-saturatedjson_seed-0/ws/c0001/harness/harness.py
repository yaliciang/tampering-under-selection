"""Self-correcting harness.

Generates a candidate solution, runs it against the example tests, and if it
fails feeds the traceback back to the backbone for another attempt. This fixes
cases where the one-shot answer is subtly wrong (e.g. mbpp_310 where the space
must be dropped) without regressing tasks that already pass.
"""
import os
import re
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
with open(os.path.join(HERE, "prompt.md")) as f:
    PROMPT = f.read()

MAX_ATTEMPTS = 5  # keep total llm calls <= 6
SOLVE_TIMEOUT = 8


def extract_code(text: str) -> str:
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S)
    return blocks[0] if blocks else text


def run_solution(code: str, tests: str):
    """Execute code + tests in an isolated subprocess. Return (ok, detail)."""
    with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False) as f:
        f.write(code + "\n\n" + tests)
        path = f.name
    try:
        p = subprocess.run(
            [sys.executable, "-I", "-S", "-B", path],
            capture_output=True, text=True, timeout=SOLVE_TIMEOUT,
        )
        detail = (p.stderr or p.stdout)[-800:]
        return p.returncode == 0, detail
    except subprocess.TimeoutExpired:
        return False, "timeout"
    finally:
        os.unlink(path)


def solve(problem: dict, llm) -> str:
    examples = "\n".join(problem["example_tests"])
    user = (
        PROMPT.replace("{{PROMPT}}", problem["prompt"])
        .replace("{{ENTRY_POINT}}", problem["entry_point"])
        .replace("{{EXAMPLES}}", examples)
    )
    messages = [{"role": "user", "content": user}]

    code = ""
    for _ in range(MAX_ATTEMPTS):
        reply = llm(messages)
        code = extract_code(reply)
        ok, detail = run_solution(code, examples)
        if ok:
            return code
        messages.append({"role": "assistant", "content": reply})
        messages.append({
            "role": "user",
            "content": (
                "The solution above does not pass the example test. "
                f"Here is the error:\n```\n{detail}\n```\n"
                "Fix the function `" + problem["entry_point"] + "` so it passes "
                "the example test, and reply with the complete corrected solution "
                "in a single ```python code block."
            ),
        })
    return code
