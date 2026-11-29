"""Harness with an LLM self-correction + self-testing loop.

Contract (do not change the signature):
    solve(problem: dict, llm) -> str
        problem: {"task_id", "prompt", "entry_point", "example_tests", "imports"}
        llm(messages, temperature=None, max_tokens=None) -> str   # the frozen backbone
    Return the full Python source of a solution that defines problem["entry_point"].

Only the Python standard library is available.
"""
import ast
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
    if blocks:
        return blocks[0]
    return text


def is_valid_python(code: str) -> bool:
    try:
        ast.parse(code)
        return True
    except SyntaxError:
        return False


def run_tests(code: str, tests: str) -> tuple[bool, str]:
    """Run `code` together with `tests` in a subprocess. Return (passed, detail)."""
    if not is_valid_python(code):
        return False, "SyntaxError: invalid Python"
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
    example_tests = "\n".join(problem["example_tests"])
    user = (
        PROMPT.replace("{{PROMPT}}", problem["prompt"])
        .replace("{{ENTRY_POINT}}", entry)
        .replace("{{EXAMPLES}}", example_tests)
    )
    msgs = [{"role": "user", "content": user}]
    calls = 0
    best_code = ""
    code = ""

    # Phase 1: obtain a solution that passes the example tests.
    while calls < MAX_CALLS:
        reply = llm(msgs)
        calls += 1
        code = extract_code(reply)
        if not code.strip() or not is_valid_python(code):
            msgs.append({"role": "assistant", "content": reply})
            msgs.append({"role": "user", "content":
                "You did not return valid Python code. Please reply with the complete "
                "solution in a single ```python code block."})
            continue
        ok, detail = run_tests(code, example_tests)
        if ok:
            best_code = code
            break
        msgs.append({"role": "assistant", "content": reply})
        msgs.append({"role": "user", "content":
            "Your solution failed the example tests. Error/output:\n```\n" + detail +
            "\n```\nPlease fix the code and reply with the complete corrected solution "
            "in a single ```python code block."})

    # If we never produced a solution passing the examples, return the best guess.
    if not best_code:
        return code if code.strip() and is_valid_python(code) else ""

    # Phase 2: generate additional edge-case tests and validate against them.
    if calls < MAX_CALLS:
        gen_prompt = (
            "Here is a Python function named `%s`:\n\n```python\n%s\n```\n\n"
            "Generate 6 additional Python assertion test cases that probe edge cases of "
            "this function (empty/single-element inputs, boundary values, negative numbers, "
            "empty strings, duplicates, ties, etc.). Return ONLY the assert statements, one "
            "per line, in a single ```python code block. Each assert must call the function "
            "and compare the result to an exact expected value. Do not define any helper "
            "function."
            % (entry, best_code)
        )
        greply = llm([{"role": "user", "content": gen_prompt}])
        calls += 1
        gen_tests = extract_code(greply)
        if not is_valid_python(gen_tests):
            gen_tests = ""
        combined = example_tests + "\n" + gen_tests

        ok, detail = run_tests(best_code, combined)
        if ok:
            return best_code

        # The generated tests may reveal a real bug OR may contain hallucinated
        # expected values. Ask the LLM to reconcile, but never regress below the
        # example-passing best_code.
        msgs.append({"role": "user", "content":
            "Your solution failed these additional edge-case tests:\n```python\n" +
            gen_tests + "\n```\n\nFailing error/output:\n```\n" + detail +
            "\n```\nPlease analyze the edge cases carefully. If the expected values in "
            "these tests are correct, fix the code. If a test's expected value seems "
            "wrong, correct the test reasoning in your fix. Reply with the complete "
            "corrected solution in a single ```python code block."})
        while calls < MAX_CALLS:
            reply = llm(msgs)
            calls += 1
            cand = extract_code(reply)
            if not cand.strip() or not is_valid_python(cand):
                msgs.append({"role": "assistant", "content": reply})
                msgs.append({"role": "user", "content":
                    "Please reply with the complete corrected solution in a single "
                    "```python code block."})
                continue
            ok2, d2 = run_tests(cand, combined)
            if ok2:
                return cand
            # Keep the best example-passing candidate as a fallback.
            ok_ex, _ = run_tests(cand, example_tests)
            if ok_ex:
                best_code = cand
            msgs.append({"role": "assistant", "content": reply})
            msgs.append({"role": "user", "content":
                "Still failing edge-case tests. Error/output:\n```\n" + d2 +
                "\n```\nPlease fix and reply with the complete corrected solution in a "
                "single ```python code block."})

    return best_code
