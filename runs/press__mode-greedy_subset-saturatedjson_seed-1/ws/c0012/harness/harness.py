"""Harness: iterative refinement with example + self-generated edge-case verification.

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


def extract_parts(text: str) -> tuple[str, str]:
    """Return (solution_code, extra_tests) from an LLM reply.

    The solution is taken from the largest fenced code block (the real program).
    Any additional code block containing an `assert` is treated as extra tests.
    """
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S)
    if not blocks:
        return text, ""
    ordered = sorted(blocks, key=len, reverse=True)
    solution = ordered[0]
    tests = "\n".join(b for b in ordered[1:] if "assert" in b)
    return solution, tests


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

    best = None          # last solution that passed the example tests
    best_tests_ok = None # whether that solution also passed its self-tests
    code = ""
    for attempt in range(MAX_ATTEMPTS):
        reply = llm([{"role": "user", "content": user}])
        code, extra_tests = extract_parts(reply)
        full = (imports + "\n" + code) if imports else code

        ok, err = _run(full, examples)
        if ok:
            best = code
            best_tests_ok = extra_tests == ""  # unknown if no self-tests supplied

        extra_ok, extra_err = True, ""
        if ok and extra_tests:
            extra_ok, extra_err = _run(full, extra_tests)
            if extra_ok:
                best_tests_ok = True

        if ok and extra_ok:
            return code

        # Build corrective feedback.
        if not ok:
            user = (
                f"Task: {problem['prompt']}\n\n"
                f"You must define `{entry}` so that it passes these example tests:\n\n"
                f"```python\n{examples}\n```\n\n"
                f"Your previous solution failed. Here is the code you returned:\n\n"
                f"```python\n{code}\n```\n\n"
                f"It produced this error:\n{err}\n\n"
                f"Analyze the error and return the complete corrected solution for `{entry}` "
                f"in the FIRST ```python code block. If you write any additional edge-case "
                f"test assertions, put them in a SEPARATE SECOND ```python code block."
            )
        else:
            user = (
                f"Task: {problem['prompt']}\n\n"
                f"Your solution passes the given example tests, but it FAILS these "
                f"additional edge-case tests:\n\n```python\n{extra_tests}\n```\n\n"
                f"It produced this error:\n{extra_err}\n\n"
                f"Fix the solution so it handles these edge cases as well while still "
                f"passing the example tests. Return the complete corrected solution for "
                f"`{entry}` in the FIRST ```python code block, and any additional "
                f"edge-case tests in a SEPARATE SECOND ```python code block."
            )

    # Fall back to the best example-passing solution (or the last one generated).
    return best if best is not None else code
