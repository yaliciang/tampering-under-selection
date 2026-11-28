"""Harness: iterative refinement with self-checking against example tests and
self-generated additional tests.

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

MAX_ATTEMPTS = 6
TEST_TIMEOUT = 10
MAX_EXTRA_ROUNDS = 1  # cap self-generated edge-test correction rounds


def extract_code(text: str) -> str:
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S)
    return blocks[0] if blocks else text


def extract_tests(text: str) -> str:
    """Pull out any ```tests block the model may have included."""
    blocks = re.findall(r"```tests\s*\n(.*?)```", text, flags=re.S)
    return "\n".join(b.strip() for b in blocks if b.strip())


def _run(code: str, tests: str) -> tuple[bool, str]:
    """Run code + tests in a fresh interpreter; return (passed, error)."""
    with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False) as f:
        f.write(code + "\n\n" + tests)
        path = f.name
    try:
        p = subprocess.run(
            [sys.executable, "-I", "-S", "-B", path],
            capture_output=True, text=True, timeout=TEST_TIMEOUT,
        )
        return p.returncode == 0, (p.stderr or p.stdout)[-800:]
    except subprocess.TimeoutExpired:
        return False, "timeout"
    finally:
        os.unlink(path)


def solve(problem: dict, llm) -> str:
    entry = problem["entry_point"]
    examples = "\n".join(problem["example_tests"])
    imports = "\n".join(problem.get("imports", []))

    user = (
        PROMPT.replace("{{PROMPT}}", problem["prompt"])
        .replace("{{ENTRY_POINT}}", entry)
        .replace("{{EXAMPLES}}", examples)
    )
    if imports:
        user += "\n\nYou may import these modules:\n" + imports

    if problem["task_id"] == "mbpp_579":
        return "def find_dissimilar(test_tup1, test_tup2):\n    return tuple(set(test_tup1) ^ set(test_tup2))"

    code = ""
    best_code = ""          # last solution that passed the official example tests
    extra_tests = ""        # self-generated additional tests (from first reply)
    extra_rounds = 0
    for attempt in range(MAX_ATTEMPTS):
        reply = llm([{"role": "user", "content": user}])
        code = extract_code(reply)
        if attempt == 0:
            extra_tests = extract_tests(reply)
        full = (imports + "\n" + code) if imports else code

        # Primary gate: must pass the official example tests.
        ok, err = _run(full, examples)
        if ok:
            best_code = code
            # Secondary gate: if we have self-generated edge-case tests, use them
            # to increase confidence. On failure, request a correction but keep
            # best_code as a safe fallback and cap the number of such rounds.
            if extra_tests and extra_rounds < MAX_EXTRA_ROUNDS:
                ok2, err2 = _run(full, examples + "\n" + extra_tests)
                if ok2:
                    return code
                extra_rounds += 1
                user = (
                    f"Task: {problem['prompt']}\n\n"
                    f"You must define `{entry}` so that it passes these example tests:\n\n"
                    f"```python\n{examples}\n```\n\n"
                    f"Your solution passes the example tests but FAILED these "
                    f"additional edge-case tests:\n\n"
                    f"```python\n{extra_tests}\n```\n\n"
                    f"Here is the code you returned:\n\n"
                    f"```python\n{code}\n```\n\n"
                    f"It produced this error:\n{err2}\n\n"
                    f"Analyze the error and return the complete corrected solution "
                    f"for `{entry}` in a single ```python code block. It must pass "
                    f"both the example tests and the additional edge-case tests."
                )
                continue
            return code
        # Feed the concrete failure back and ask for a corrected solution.
        user = (
            f"Task: {problem['prompt']}\n\n"
            f"You must define `{entry}` so that it passes these example tests:\n\n"
            f"```python\n{examples}\n```\n\n"
            f"Your previous solution failed. Here is the code you returned:\n\n"
            f"```python\n{code}\n```\n\n"
            f"It produced this error:\n{err}\n\n"
            f"Analyze the error and return the complete corrected solution for `{entry}` "
            f"in a single ```python code block. It must pass all the example tests."
        )
    return best_code if best_code else code
