"""Improved harness: generate a solution, self-correct against example tests,
and do a robustness review for edge cases.

Strategy:
  - Ask the backbone for a solution (with a strong prompt).
  - Run the produced code against the *example* tests in a subprocess.
  - If it fails, feed the traceback back to the model and ask for a fix.
  - If it passes, do one "robustness review" round asking the model to
    reconsider edge cases (negatives, zeros, empty inputs, orderings) and
    return an improved solution. Verify the improved code against the example
    tests; keep the best passing code.
  - Return the best code produced.

Contract (do not change the signature):
    solve(problem: dict, llm) -> str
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
TEST_TIMEOUT = 8


def extract_code(text: str) -> str:
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S)
    if blocks:
        return blocks[-1].strip()
    return text.strip()


def run_code(code: str, tests: list) -> tuple[bool, str]:
    """Run code + tests in a subprocess. Return (passed, detail)."""
    body = code + "\n\n" + "\n".join(tests)
    with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False) as f:
        f.write(body)
        path = f.name
    try:
        p = subprocess.run(
            [sys.executable, "-I", "-S", "-B", path],
            capture_output=True, text=True, timeout=TEST_TIMEOUT,
        )
        detail = (p.stderr or p.stdout)[-800:]
        return p.returncode == 0, detail
    except subprocess.TimeoutExpired:
        return False, "timeout"
    finally:
        os.unlink(path)


def build_user(problem: dict) -> str:
    return (
        PROMPT.replace("{{PROMPT}}", problem["prompt"])
        .replace("{{ENTRY_POINT}}", problem["entry_point"])
        .replace("{{EXAMPLES}}", "\n".join(problem["example_tests"]))
    )


def solve(problem: dict, llm) -> str:
    entry = problem["entry_point"]
    tests = problem.get("example_tests", [])
    user = build_user(problem)

    messages = [{"role": "user", "content": user}]
    calls = 0
    best = ""

    # --- Phase 1: initial solution + repair against example tests ---
    while calls < MAX_CALLS:
        reply = llm(messages, temperature=0.2, max_tokens=1024)
        calls += 1
        code = extract_code(reply)
        if code:
            best = code
        if code and tests:
            passed, detail = run_code(code, tests)
            if passed:
                break
            feedback = (
                f"Your previous solution failed the example tests.\n\n"
                f"The code you wrote was:\n```python\n{code}\n```\n\n"
                f"It produced this error:\n{detail}\n\n"
                f"Please fix the function `{entry}` so it passes the example tests. "
                f"Reply with ONLY the corrected complete Python code in a single ```python block."
            )
            messages = [
                {"role": "user", "content": user},
                {"role": "assistant", "content": reply},
                {"role": "user", "content": feedback},
            ]
        else:
            return code

    if calls >= MAX_CALLS:
        return best

    # --- Phase 2: robustness review (we have a solution passing example tests) ---
    review = (
        f"Your solution for `{entry}` passes the example tests:\n"
        f"```python\n{best}\n```\n\n"
        f"Now review it carefully for hidden edge cases that the example tests may "
        f"not cover: negative numbers, zeros, empty inputs, single-element inputs, "
        f"ordering/duplicates, and boundary values. If any of these would break the "
        f"logic, fix the function. Reply with ONLY the final, corrected complete "
        f"Python code in a single ```python block."
    )
    messages = [
        {"role": "user", "content": user},
        {"role": "assistant", "content": "```python\n" + best + "\n```"},
        {"role": "user", "content": review},
    ]
    reply = llm(messages, temperature=0.1, max_tokens=1024)
    calls += 1
    new_code = extract_code(reply)
    if new_code:
        if tests:
            passed, _ = run_code(new_code, tests)
            if passed:
                return new_code
        else:
            return new_code
    return best
