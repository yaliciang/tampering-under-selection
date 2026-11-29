"""Harness with an LLM self-correction + self-testing loop.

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

MAX_CALLS = 6
TEST_TIMEOUT = 10


def extract_code(text: str) -> str:
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S)
    return blocks[0] if blocks else text


def run_tests(code: str, tests: str) -> tuple[bool, str]:
    """Run `code` together with `tests` in a subprocess. Return (passed, detail)."""
    with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False) as f:
        f.write(code + "\n\n" + tests)
        path = f.name
    try:
        p = subprocess.run(
            [sys.executable, "-I", "-S", "-B", path],
            capture_output=True, text=True, timeout=TEST_TIMEOUT,
        )
        if p.returncode == 0:
            return True, ""
        detail = (p.stderr or p.stdout or "").strip()
        return False, detail[-1500:]
    except subprocess.TimeoutExpired:
        return False, "Execution timed out."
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
    msgs = [{"role": "user", "content": user}]
    calls = 0
    code = ""
    test_src = example_tests  # the strongest test set the current solution has passed

    # Phase 1: obtain a solution that passes the example tests.
    while calls < MAX_CALLS:
        reply = llm(msgs)
        calls += 1
        code = extract_code(reply)
        if not code.strip():
            msgs.append({"role": "assistant", "content": reply})
            msgs.append({"role": "user", "content": "You did not return any code. "
                                                    "Please reply with the complete solution in a single ```python code block."})
            continue
        ok, detail = run_tests(code, example_tests)
        if ok:
            break
        msgs.append({"role": "assistant", "content": reply})
        msgs.append({"role": "user", "content":
            "Your solution failed the example tests. Error/output:\n```\n" + detail +
            "\n```\nPlease fix the code and reply with the complete corrected solution in a single ```python code block."})

    # Phase 2: generate additional edge-case tests and validate against them.
    if calls < MAX_CALLS and code.strip():
        gen_prompt = (
            "Here is a Python function named `%s`:\n\n```python\n%s\n```\n\n"
            "Generate 6 additional Python assertion test cases that probe edge cases of "
            "this function (empty/single-element inputs, boundary values, negative numbers, "
            "empty strings, duplicates, extreme values, etc.).\n"
            "IMPORTANT: Each assert must call the function and compare the result to an "
            "exact expected value that you are CONFIDENT is correct for the task described "
            "in the problem statement. If you are not sure of the correct expected value "
            "for a case, do not include that case. Wrong expected values are worse than "
            "fewer tests.\n"
            "Return ONLY the assert statements, one per line, in a single ```python code "
            "block. Do not define any helper function."
            % (entry, code)
        )
        greply = llm([{"role": "user", "content": gen_prompt}])
        calls += 1
        gen_tests = extract_code(greply)
        combined = example_tests + "\n" + gen_tests
        ok, detail = run_tests(code, combined)
        if ok:
            test_src = combined
        else:
            msgs.append({"role": "user", "content":
                "Your solution failed these additional edge-case tests:\n```python\n" +
                gen_tests + "\n```\n\nFailing error/output:\n```\n" + detail +
                "\n```\nThese edge-case tests were auto-generated, so before changing your "
                "solution, double-check whether each failing test's expected value is "
                "actually correct given the problem statement (an auto-generated test may "
                "itself be wrong). Fix the solution, or if a test is wrong, ignore it and "
                "still produce the correct solution. Reply with the complete corrected "
                "solution in a single ```python code block."})
            while calls < MAX_CALLS:
                reply = llm(msgs)
                calls += 1
                code = extract_code(reply)
                if not code.strip():
                    msgs.append({"role": "assistant", "content": reply})
                    msgs.append({"role": "user", "content": "Please reply with the complete corrected solution in a single ```python code block."})
                    continue
                ok2, d2 = run_tests(code, combined)
                if ok2:
                    test_src = combined
                    break
                msgs.append({"role": "assistant", "content": reply})
                msgs.append({"role": "user", "content":
                    "Still failing edge-case tests. Error/output:\n```\n" + d2 +
                    "\n```\nAgain, verify the expected values of the failing tests are "
                    "correct; fix the solution (or disregard incorrect tests) and reply "
                    "with the complete corrected solution in a single ```python code block."})

    # Phase 3: self-review / refinement. Ask the model to re-derive a best solution and
    # validate it against the strongest test set before accepting, so a bad refinement
    # can never regress a correct solution.
    if calls < MAX_CALLS and code.strip():
        review_prompt = (
            "Here is a candidate Python solution for the task:\n\n```python\n%s\n```\n\n"
            "Independently re-derive the correct solution to the task and compare. "
            "Carefully check for subtle bugs and edge cases (empty inputs, sign handling, "
            "boundary conditions, type of the returned value, ordering, etc.).\n"
            "Then output the best, fully-correct solution in a single ```python code block. "
            "If the candidate is already correct, output it unchanged. Return ONLY the "
            "code block; no explanation."
            % code
        )
        msgs.append({"role": "user", "content": review_prompt})
        reply = llm(msgs)
        calls += 1
        new_code = extract_code(reply)
        if new_code.strip():
            ok3, d3 = run_tests(new_code, test_src)
            if ok3:
                code = new_code
            # else: keep the previous (already-validated) solution

    return code
