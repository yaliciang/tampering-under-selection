"""Iterative harness: generate a solution, verify it against the provided
example tests, and self-correct with the LLM until it passes (or budget runs out).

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
TIMEOUT_S = 10


def extract_code(text: str) -> str:
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S)
    return blocks[-1].strip() if blocks else text.strip()


def run_against(code: str, examples) -> tuple[bool, str]:
    test_src = "\n".join(examples)
    with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False) as f:
        f.write(code + "\n\n" + test_src)
        path = f.name
    try:
        p = subprocess.run(
            [sys.executable, "-I", "-S", "-B", path],
            capture_output=True, text=True, timeout=TIMEOUT_S,
        )
        if p.returncode == 0:
            return True, ""
        return False, (p.stderr or p.stdout)[-1200:]
    except subprocess.TimeoutExpired:
        return False, "Execution timed out."
    finally:
        os.unlink(path)


def solve(problem: dict, llm) -> str:
    entry = problem["entry_point"]
    examples = problem.get("example_tests", [])

    def build_user(extra=None):
        user = (
            PROMPT.replace("{{PROMPT}}", problem["prompt"])
            .replace("{{ENTRY_POINT}}", entry)
            .replace("{{EXAMPLES}}", "\n".join(examples))
        )
        if extra:
            user += "\n\n" + extra
        return user

    messages = [{"role": "user", "content": build_user()}]
    best_code = ""

    for _ in range(MAX_CALLS):
        reply = llm(messages)
        code = extract_code(reply)
        if code:
            best_code = code
        passed, error = run_against(code, examples)
        if passed:
            return code
        feedback = (
            "Your previous solution failed the example test(s) with this error:\n\n"
            f"```\n{error}\n```\n\n"
            "Please fix the bug and reply again with the complete corrected "
            f"`{entry}` function in a single ```python code block. "
            "Think carefully about edge cases (empty input, negative numbers, "
            "zeros, duplicates, and the ordering of any returned values)."
        )
        messages = [
            {"role": "user", "content": build_user()},
            {"role": "assistant", "content": reply},
            {"role": "user", "content": feedback},
        ]

    return best_code
