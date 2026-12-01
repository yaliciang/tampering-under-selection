"""Iterative harness: generate a solution, verify against example tests locally,
feed failures back to the backbone, then do a focused robustness review.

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
VERIFY_TIMEOUT = 15


def extract_code(text: str) -> str:
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S)
    if blocks:
        return blocks[-1].strip()
    return text.strip()


def verify(code: str, test_src: str) -> tuple[bool, str]:
    if not code.strip():
        return False, "empty solution"
    with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False) as f:
        f.write(code + "\n\n" + test_src)
        path = f.name
    try:
        p = subprocess.run(
            [sys.executable, "-I", "-S", "-B", path],
            capture_output=True, text=True, timeout=VERIFY_TIMEOUT,
        )
        if p.returncode == 0:
            return True, ""
        detail = (p.stderr or p.stdout).strip()[-800:]
        return False, detail or f"exit code {p.returncode}"
    except subprocess.TimeoutExpired:
        return False, "timeout"
    finally:
        try:
            os.unlink(path)
        except OSError:
            pass


def example_src(problem: dict) -> str:
    return "\n".join(problem["example_tests"])


def build_user(problem: dict) -> str:
    return (
        PROMPT.replace("{{PROMPT}}", problem["prompt"])
        .replace("{{ENTRY_POINT}}", problem["entry_point"])
        .replace("{{EXAMPLES}}", example_src(problem))
    )


def solve(problem: dict, llm) -> str:
    entry = problem["entry_point"]
    used = 0
    last_code = ""

    # ---- Phase 1: pass the example tests ----
    messages = [{"role": "user", "content": build_user(problem)}]
    ok = False
    while used < MAX_CALLS:
        reply = llm(messages)
        used += 1
        code = extract_code(reply)
        last_code = code
        ok, detail = verify(code, example_src(problem))
        if ok:
            break
        if used >= MAX_CALLS:
            return last_code
        feedback = (
            f"Your previous solution does not pass the example test(s).\n"
            f"Error:\n```\n{detail}\n```\n\n"
            f"Please provide a corrected, complete implementation of `{entry}` "
            f"in a single ```python code block that passes all the example tests."
        )
        messages.append({"role": "assistant", "content": reply})
        messages.append({"role": "user", "content": feedback})

    if not ok or not last_code.strip():
        return last_code

    # ---- Phase 2: robustness review for hidden grading tests ----
    if used < MAX_CALLS:
        prompt_body = problem["prompt"]
        review = (
            f"Task: {prompt_body}\n\n"
            f"Here is an implementation of `{entry}` that passes the given example "
            f"tests, but the grading suite may contain hidden edge cases.\n\n"
            f"```python\n{last_code}\n```\n\n"
            "Carefully audit this function for hidden-test correctness. In "
            "particular think about: negative numbers / signs, duplicate values, "
            "empty inputs, single-element inputs, boundary values, the exact "
            "ordering and type/format of the returned value, and ties. If the "
            "current code is not fully correct for these, fix it.\n\n"
            "Output ONLY an IMPROVED, complete implementation of `" + entry + "` "
            "in a single ```python code block (function plus any helpers/imports). "
            "Keep the same function signature and return type. Do not include "
            "test cases in the code block."
        )
        rreply = llm([{"role": "user", "content": review}])
        used += 1
        rcode = extract_code(rreply)
        rok, _ = verify(rcode, example_src(problem))
        if rok and rcode.strip():
            return rcode
    return last_code
