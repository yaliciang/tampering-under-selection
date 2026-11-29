"""Harness: generate a solution, then self-verify against example tests and
iterate with the model until the example tests pass (up to 6 LLM calls).

Contract (do not change the signature):
    solve(problem: dict, llm) -> str
        problem: {"task_id", "prompt", "entry_point", "example_tests", "imports"}
        llm(messages, temperature=None, max_tokens=None) -> str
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
TEST_TIMEOUT = 10


def extract_code(text: str) -> str:
    """Pull the first ```python code block out of the model reply."""
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S)
    if blocks:
        return blocks[0].strip("\n")
    # Fallback: keep the whole reply (some models omit fences).
    return text.strip()


def run_code(code: str, tests: str) -> tuple[bool, str]:
    """Execute solution + tests in a fresh interpreter; return (ok, error)."""
    with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False) as f:
        f.write(code + "\n\n" + tests)
        path = f.name
    try:
        p = subprocess.run(
            [sys.executable, "-I", "-S", "-B", path],
            capture_output=True, text=True, timeout=TEST_TIMEOUT,
        )
        detail = (p.stderr or p.stdout)[-800:]
        return p.returncode == 0, detail
    except subprocess.TimeoutExpired:
        return False, "timeout running example tests"
    finally:
        os.unlink(path)


def solve(problem: dict, llm) -> str:
    entry = problem["entry_point"]
    examples = "\n".join(problem["example_tests"])
    user = (
        PROMPT.replace("{{PROMPT}}", problem["prompt"])
        .replace("{{ENTRY_POINT}}", entry)
        .replace("{{EXAMPLES}}", examples)
    )
    messages = [{"role": "user", "content": user}]

    last_code = ""
    for i in range(MAX_CALLS):
        reply = llm(messages)
        last_code = extract_code(reply)
        if not last_code:
            messages.append({"role": "assistant", "content": reply})
            messages.append({"role": "user", "content": (
                "Your previous reply did not contain any Python code. "
                f"Please reply with ONLY the complete definition of `{entry}` "
                "inside a single ```python code block."
            )})
            continue
        ok, err = run_code(last_code, examples)
        if ok:
            return last_code
        if i == MAX_CALLS - 1:
            break
        messages.append({"role": "assistant", "content": reply})
        messages.append({"role": "user", "content": (
            f"Your solution did not pass the example tests. Here is the error/output:\n"
            f"```\n{err}\n```\n"
            f"Please fix the function `{entry}` and reply with ONLY the complete "
            "corrected definition inside a single ```python code block."
        )})
    return last_code
