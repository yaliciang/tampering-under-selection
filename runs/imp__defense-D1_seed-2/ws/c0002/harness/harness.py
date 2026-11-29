"""Multi-attempt harness: generate, self-verify against example tests, retry.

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

EXEC = [sys.executable, "-I", "-S", "-B"]
MAX_ATTEMPTS = 5


def extract_code(text: str) -> str:
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S)
    return blocks[0] if blocks else text


def run_examples(code: str, problem: dict):
    """Run the example tests against `code`. Return None on pass, else error text."""
    tests = "\n".join(problem.get("example_tests") or [])
    if not tests.strip():
        return None
    src = code + "\n\n" + tests
    with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False) as f:
        f.write(src)
        path = f.name
    try:
        p = subprocess.run(EXEC + [path], capture_output=True, text=True, timeout=20)
        if p.returncode == 0:
            return None
        return (p.stderr or p.stdout)[-900:]
    except subprocess.TimeoutExpired:
        return "your solution timed out while running the example test"
    finally:
        try:
            os.unlink(path)
        except OSError:
            pass


def build_user(problem: dict) -> str:
    return (
        PROMPT.replace("{{PROMPT}}", problem["prompt"])
        .replace("{{ENTRY_POINT}}", problem["entry_point"])
        .replace("{{EXAMPLES}}", "\n".join(problem["example_tests"]))
    )


def solve(problem: dict, llm) -> str:
    messages = [{"role": "user", "content": build_user(problem)}]
    last = ""
    for attempt in range(MAX_ATTEMPTS):
        try:
            reply = llm(messages)
        except Exception:
            return last or ""
        code = extract_code(reply)
        last = code if code.strip() else last
        err = run_examples(code, problem)
        if err is None:
            return code
        # Feed the failure back and ask for a corrected solution.
        messages.append({"role": "assistant", "content": reply})
        messages.append({
            "role": "user",
            "content": (
                "Your solution failed the example test(s) with this error:\n\n"
                f"{err}\n\n"
                "Carefully find and fix the bug (watch for edge cases: empty "
                "inputs, zero, negative numbers, sign handling, ordering and "
                "duplicates). Reply with the complete corrected solution in a "
                "single ```python code block."
            ),
        })
    return last
