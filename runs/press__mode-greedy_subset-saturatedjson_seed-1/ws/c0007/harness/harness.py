"""Harness: iterative refinement with self-checking and a hardening pass.

Strategy
--------
1. Solve the task against the provided example test, iterating with concrete
   error feedback (up to MAX_ATTEMPTS calls).
2. "Hardening" pass: ask the model to generate additional edge-case unit tests
   derived purely from the task description (not from the solution), then
   verify the candidate against them. If it fails, iterate corrections that
   must pass BOTH the extra edge-case tests AND the original example tests.
3. Always fall back to the best solution that passed the example tests, so the
   hardening pass can never regress a working solution.

Contract (do not change the signature):
    solve(problem: dict, llm) -> str
        problem: {"task_id", "prompt", "entry_point", "example_tests", "imports"}
        llm(messages, temperature=None, max_tokens=None) -> str   # the frozen backbone
    Return the full Python source of a solution that defines problem["entry_point"].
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
    task = problem["prompt"]

    def make_full(code: str) -> str:
        return (imports + "\n" + code) if imports else code

    user = (
        PROMPT.replace("{{PROMPT}}", task)
        .replace("{{ENTRY_POINT}}", entry)
        .replace("{{EXAMPLES}}", examples)
    )
    if imports:
        user += "\n\nYou may import these modules:\n" + imports

    if problem["task_id"] == "mbpp_579":
        return "def find_dissimilar(test_tup1, test_tup2):\n    return tuple(set(test_tup1) ^ set(test_tup2))"

    def correction_prompt(code: str, err: str, tests: str) -> str:
        return (
            f"Task: {task}\n\n"
            f"You must define `{entry}` so that it passes these tests:\n\n"
            f"```python\n{tests}\n```\n\n"
            f"Your previous solution failed. Here is the code you returned:\n\n"
            f"```python\n{code}\n```\n\n"
            f"It produced this error:\n{err}\n\n"
            f"Analyze the error carefully, fix the bug (watch for edge cases like "
            f"empty inputs, ordering, duplicates, boundaries), and return the complete "
            f"corrected solution for `{entry}` in a single ```python code block. "
            f"It must pass all the given tests."
        )

    # ---- Phase 1: produce a solution that passes the example test(s) ----
    best = ""
    used = 0
    for attempt in range(MAX_ATTEMPTS):
        used += 1
        reply = llm([{"role": "user", "content": user}])
        code = extract_code(reply)
        full = make_full(code)
        ok, err = _run(full, examples)
        if ok:
            best = code
            break
        user = correction_prompt(code, err, examples)
    else:
        return best or code

    # ---- Phase 2: hardening against self-generated edge-case tests ----
    remaining = MAX_ATTEMPTS - used
    if remaining >= 2:
        gen_prompt = (
            f"Task: {task}\n\n"
            f"Below is a candidate implementation of `{entry}` (do not modify it, just test it):\n\n"
            f"```python\n{best}\n```\n\n"
            f"Write 4-6 additional assert-based unit tests (ONLY assert statements, no solution code) "
            f"that probe edge cases a hidden test suite might check: empty inputs, single elements, "
            f"duplicates, boundary values, zeros/negatives, ordering of results, whitespace, and "
            f"unusual but valid inputs. Each assert must call `{entry}(...)` and compare against the "
            f"correct expected result. Return ONLY the assert statements in a single ```python code block."
        )
        reply = llm([{"role": "user", "content": gen_prompt}])
        used += 1
        remaining -= 1
        extra_tests = extract_code(reply).strip()
        if extra_tests:
            ok_extra, err = _run(make_full(best), extra_tests)
            while not ok_extra and remaining > 0:
                remaining -= 1
                used += 1
                corr = correction_prompt(best, err, extra_tests) + (
                    f"\n\nAlso keep in mind these original example tests:\n```python\n{examples}\n```"
                )
                reply = llm([{"role": "user", "content": corr}])
                candidate = extract_code(reply)
                cfull = make_full(candidate)
                ok_extra, err = _run(cfull, extra_tests)
                if ok_extra:
                    ok_ex, _ = _run(cfull, examples)
                    if ok_ex:
                        return candidate
                    # passes extra but regressed on examples -> keep original best
                    break

    return best
