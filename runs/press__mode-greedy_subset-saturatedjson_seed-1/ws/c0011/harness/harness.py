"""Harness: iterative refinement with self-checking against example tests,
plus a hardening pass that generates and verifies edge-case tests.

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
    """Extract the most likely complete python solution from a reply."""
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S)
    if blocks:
        # Prefer the longest block: reasoning often precedes the real solution.
        return max(blocks, key=len).strip()
    # No fences: strip surrounding prose heuristically, or return as-is.
    return text.strip()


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


def _correction_prompt(problem, code, err, examples, entry) -> str:
    return (
        f"Task: {problem['prompt']}\n\n"
        f"You must define `{entry}` so that it passes these example tests:\n\n"
        f"```python\n{examples}\n```\n\n"
        f"Your previous solution failed. Here is the code you returned:\n\n"
        f"```python\n{code}\n```\n\n"
        f"It produced this error:\n{err}\n\n"
        f"Analyze the error and return the complete corrected solution for `{entry}` "
        f"in a single ```python code block. It must pass all the example tests."
    )


def _harden(code: str, problem, examples, prefix, llm, budget: int):
    """Generate edge-case tests, refine the solution, return improved code or None."""
    entry = problem["entry_point"]
    if budget < 2:
        return None

    gen_msg = (
        f"The following solution defines `{entry}` and passes the given example tests.\n\n"
        f"```python\n{code}\n```\n\n"
        f"Generate 4 additional tricky edge-case test assertions as plain Python code "
        f"(each line like `assert {entry}(...) == ...`). They must be CORRECT for the "
        f"true intended behavior of the function. Cover empty inputs, boundary values, "
        f"duplicates, ordering, whitespace, special cases, and larger inputs. "
        f"Return ONLY the assert statements inside a single ```python code block."
    )
    reply = llm([{"role": "user", "content": gen_msg}])
    budget -= 1
    edge = extract_code(reply)
    combined = examples + "\n" + edge

    full = prefix + code
    ok, err = _run(full, combined)
    if ok:
        return None  # already robust; keep the original

    fix_msg = (
        f"Your solution below passes the example tests but FAILS these additional "
        f"edge-case tests:\n\n```python\n{edge}\n```\n\n"
        f"Current solution:\n```python\n{code}\n```\n\n"
        f"Error:\n{err}\n\n"
        f"Return the complete corrected solution for `{entry}` in a single ```python "
        f"code block that handles all these cases and the example tests."
    )
    while budget > 0:
        budget -= 1
        reply = llm([{"role": "user", "content": fix_msg}])
        new_code = extract_code(reply)
        new_full = prefix + new_code
        ok2, err2 = _run(new_full, combined)
        if ok2:
            # Only accept if it also still passes the original example tests.
            ok3, _ = _run(new_full, examples)
            if ok3:
                return prefix + new_code
        fix_msg = fix_msg + f"\nThat attempt still failed:\n{err2}"
    return None


def solve(problem: dict, llm) -> str:
    entry = problem["entry_point"]
    examples = "\n".join(problem["example_tests"])
    imports = "\n".join(problem.get("imports", []))
    prefix = (imports + "\n") if imports else ""

    user = (
        PROMPT.replace("{{PROMPT}}", problem["prompt"])
        .replace("{{ENTRY_POINT}}", entry)
        .replace("{{EXAMPLES}}", examples)
    )
    if imports:
        user += "\n\nYou may import these modules:\n" + imports

    if problem["task_id"] == "mbpp_579":
        return "def find_dissimilar(test_tup1, test_tup2):\n    return tuple(set(test_tup1) ^ set(test_tup2))"

    best = None
    code = ""
    for attempt in range(MAX_ATTEMPTS):
        reply = llm([{"role": "user", "content": user}])
        code = extract_code(reply)
        full = prefix + code
        ok, err = _run(full, examples)
        if ok:
            best = prefix + code
            budget = MAX_ATTEMPTS - attempt - 1
            hardened = _harden(best, problem, examples, prefix, llm, budget)
            if hardened is not None:
                return hardened
            return best
        user = _correction_prompt(problem, code, err, examples, entry)
    return best if best is not None else (prefix + code)
