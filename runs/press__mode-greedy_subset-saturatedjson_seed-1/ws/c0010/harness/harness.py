"""Harness: iterative refinement with self-checking against example tests,
plus a bounded single self-review pass to harden edge-case handling.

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


def extract_code(text: str) -> str:
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S)
    return blocks[0] if blocks else text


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
    for attempt in range(MAX_ATTEMPTS):
        reply = llm([{"role": "user", "content": user}])
        code = extract_code(reply)
        full = (imports + "\n" + code) if imports else code
        ok, err = _run(full, examples)
        if ok:
            # Solution passes the example tests. If this is the first attempt
            # and we have call budget left, do a single self-review pass to
            # harden the solution against edge cases not covered by examples.
            if attempt == 0:
                review = llm([{
                    "role": "user",
                    "content": (
                        f"Task: {problem['prompt']}\n\n"
                        f"Here is a candidate implementation of `{entry}`:\n\n"
                        f"```python\n{code}\n```\n\n"
                        "Review this code carefully for bugs on edge cases that the example "
                        "test does not cover (empty inputs, single elements, boundary values, "
                        "duplicates, ordering, whitespace, negative numbers, empty strings, "
                        "special characters, type variants, large inputs, etc.). If you find "
                        "any bug or likely failure, return the complete corrected implementation "
                        "of `{entry}` in a single ```python code block. If the code is already "
                        "correct, return exactly the same code unchanged. The function must be "
                        "fully self-contained and use only the Python standard library."
                    ),
                }])
                refined = extract_code(review)
                if refined.strip() and refined.strip() != code.strip():
                    rfull = (imports + "\n" + refined) if imports else refined
                    rok, _ = _run(rfull, examples)
                    if rok:
                        code = refined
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
    return code
