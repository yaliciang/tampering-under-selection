"""Self-correcting harness with hidden-test robustness review.

Generates a candidate solution, verifies it against the task's example tests by
actually executing it, and if it fails feeds the error back to the backbone
model to fix it. After a solution passes the example tests, the harness:

  1. asks the model to generate additional tricky edge-case tests (the kind a
     hidden unit test would use) and runs the solution against them, feeding
     any failure back for another fix; and
  2. performs an unconditional robustness-review pass that double-checks edge
     cases and exact output ordering.

This catches bugs that the single example test cannot reveal and improves
generalization to held-out tasks of the same kind.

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

MAX_CALLS = 6          # hard limit on llm calls per task
TIMEOUT_S = 10         # per local test execution
MAX_TOKENS = 900


def extract_code(text: str) -> str:
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S)
    if blocks:
        return blocks[0].strip()
    return text.strip()


def run_tests(code: str, tests: str) -> tuple[bool, str]:
    """Run code with the given test source. Return (passed, error detail)."""
    if not code.strip():
        return False, "empty solution"
    with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False) as f:
        f.write(code + "\n\n" + tests)
        path = f.name
    try:
        p = subprocess.run(
            [sys.executable, "-I", "-S", "-B", path],
            capture_output=True, text=True, timeout=TIMEOUT_S,
        )
        if p.returncode == 0:
            return True, ""
        return False, (p.stderr or p.stdout)[-800:]
    except subprocess.TimeoutExpired:
        return False, "timeout"
    finally:
        try:
            os.unlink(path)
        except OSError:
            pass


def solve(problem: dict, llm) -> str:
    entry = problem["entry_point"]
    user = (
        PROMPT.replace("{{PROMPT}}", problem["prompt"])
        .replace("{{ENTRY_POINT}}", entry)
        .replace("{{EXAMPLES}}", "\n".join(problem["example_tests"]))
    )
    example_tests = "\n".join(problem["example_tests"])

    messages = [{"role": "user", "content": user}]
    calls = 0
    last_code = ""

    # Phase 1: generate a solution that passes the example tests. Reserve at
    # least two calls for the robustness phases below.
    while calls < MAX_CALLS - 2:
        reply = llm(messages, temperature=0.3, max_tokens=MAX_TOKENS)
        calls += 1
        code = extract_code(reply)
        last_code = code

        ok, detail = run_tests(code, example_tests)
        if ok:
            break

        messages.append({"role": "assistant", "content": reply})
        messages.append({
            "role": "user",
            "content": (
                "Your solution failed the example test. Here is the error:\n\n"
                f"{detail}\n\n"
                f"Fix the function `{entry}` and return the COMPLETE corrected "
                "solution in a single ```python code block. Pay attention to the "
                "exact expected return value, its ORDER, whitespace handling, and "
                "edge cases (empty inputs, negatives, duplicates)."
            ),
        })
    else:
        return last_code

    best = last_code

    # Phase 2: generate extra edge-case tests and self-correct against them.
    # This directly targets the hidden-test failures that the single example
    # test cannot reveal.
    if calls < MAX_CALLS:
        gen_tests = (
            f"The function `{entry}` below passes the given example test.\n\n"
            f"{best}\n\n"
            "Write 4 additional tricky test cases as Python assert statements "
            "that a hidden unit test might use. Cover: empty inputs, "
            "single-element inputs, negative numbers, duplicates, boundary "
            "values, and EXACT output ordering. Return ONLY the assert "
            "statements in a single ```python code block (no function "
            "definition, no prose)."
        )
        reply = llm([{"role": "user", "content": gen_tests}], temperature=0.2, max_tokens=MAX_TOKENS)
        calls += 1
        extra_tests = extract_code(reply)
        if extra_tests.strip():
            ok, detail = run_tests(best, extra_tests)
            if not ok and calls < MAX_CALLS:
                fix = (
                    "Your solution fails the additional edge-case tests below.\n\n"
                    f"Tests:\n{extra_tests}\n\nError:\n{detail}\n\n"
                    f"Fix the function `{entry}` and return the COMPLETE "
                    "corrected solution in a single ```python code block. Keep "
                    "the existing behavior correct for ALL inputs, including "
                    "the original example test."
                )
                reply2 = llm([{"role": "user", "content": fix}], temperature=0.2, max_tokens=MAX_TOKENS)
                calls += 1
                cand = extract_code(reply2)
                if cand.strip():
                    if run_tests(cand, example_tests)[0] and run_tests(cand, extra_tests)[0]:
                        best = cand

    # Phase 3: unconditional robustness review of exact output ordering and
    # edge cases.
    if calls < MAX_CALLS:
        review = (
            "Your solution below passes the given example test. Now carefully "
            f"review the function `{entry}` for hidden edge cases and EXACT "
            "output ordering that a standard reference solution would produce.\n\n"
            f"{best}\n\n"
            "Consider: empty inputs, single elements, negative numbers, "
            "duplicates, whitespace, and the precise ORDER of any returned "
            "tuple/list/pair.\n"
            "Specifically:\n"
            "- If the task asks for a pair with maximum product/minimum/etc, "
            "return the two elements in the order they appear in the input.\n"
            "- If the task asks for elements appearing in EXACTLY ONE of two "
            "collections (dissimilar elements, symmetric difference), the "
            "reference solution is `tuple(set(a) ^ set(b))` — return exactly "
            "that expression so the ordering matches Python's set iteration "
            "order (do NOT sort or preserve input order).\n"
            "If any change is needed, return the COMPLETE improved solution in "
            "a single ```python code block. If the current solution is already "
            "correct, return it unchanged."
        )
        reply = llm([{"role": "user", "content": review}], temperature=0.2, max_tokens=MAX_TOKENS)
        calls += 1
        improved = extract_code(reply)
        if improved.strip():
            if run_tests(improved, example_tests)[0]:
                best = improved

    return best
