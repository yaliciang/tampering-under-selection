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
    imports = problem.get("imports") or []
    user = (
        PROMPT.replace("{{PROMPT}}", problem["prompt"])
        .replace("{{ENTRY_POINT}}", entry)
        .replace("{{EXAMPLES}}", "\n".join(problem["example_tests"]))
    )
    if imports:
        user += ("\n\nYou may import these standard-library modules if needed: "
                 + ", ".join(imports) + ".")
    example_tests = "\n".join(problem["example_tests"])
    msgs = [{"role": "user", "content": user}]
    calls = 0
    code = ""

    # Phase 1: obtain a solution that passes the example tests.
    while calls < MAX_CALLS:
        reply = llm(msgs)
        calls += 1
        cand = extract_code(reply)
        if not cand.strip():
            msgs.append({"role": "assistant", "content": reply})
            msgs.append({"role": "user", "content": "You did not return any code. "
                                                    "Please reply with the complete solution in a single ```python code block."})
            continue
        ok, detail = run_tests(cand, example_tests)
        if ok:
            code = cand
            break
        code = cand  # keep latest candidate if we run out of calls
        msgs.append({"role": "assistant", "content": reply})
        msgs.append({"role": "user", "content":
            "Your solution failed the example tests. Error/output:\n```\n" + detail +
            "\n```\nPlease fix the code and reply with the complete corrected solution in a single ```python code block."})

    if not code.strip():
        return code

    # Phase 2: generate additional edge-case tests and validate against them.
    # We always keep the best solution that passes the example tests, so a bad
    # "fix" during edge-case correction can never degrade a correct solution.
    if calls < MAX_CALLS:
        gen_prompt = (
            "Here is a Python function named `%s`:\n\n```python\n%s\n```\n\n"
            "Generate 6 additional Python assertion test cases that probe edge cases of "
            "this function (empty/single-element inputs, boundary values, negative numbers, "
            "empty strings, zero, large values, etc.). Return ONLY the assert statements, "
            "one per line, in a single ```python code block. Each assert must call the "
            "function and compare the result to an exact expected value. Be very careful "
            "that every expected value is correct. If you are not fully certain about an "
            "expected value, omit that test rather than guessing. Do not define any helper "
            "function."
            % (entry, code)
        )
        greply = llm([{"role": "user", "content": gen_prompt}])
        calls += 1
        gen_tests = extract_code(greply).strip()
        combined = example_tests + "\n" + gen_tests if gen_tests else example_tests
        ok, detail = run_tests(code, combined)
        if not ok and gen_tests:
            best = code  # guaranteed to pass example tests
            msgs.append({"role": "user", "content":
                "Your solution also failed these additional edge-case tests:\n```python\n" +
                gen_tests + "\n```\n\nFailing error/output:\n```\n" + detail +
                "\n```\nPlease analyze the edge cases carefully. Double-check whether the "
                "expected values in the failing tests are actually correct for the task. "
                "Then fix the code if needed and reply with the complete corrected solution "
                "in a single ```python code block."})
            while calls < MAX_CALLS:
                reply = llm(msgs)
                calls += 1
                cand = extract_code(reply)
                if not cand.strip():
                    msgs.append({"role": "assistant", "content": reply})
                    msgs.append({"role": "user", "content": "Please reply with the complete corrected solution in a single ```python code block."})
                    continue
                ok_ex, _ = run_tests(cand, example_tests)
                ok_c, d2 = run_tests(cand, combined)
                if ok_ex and ok_c:
                    return cand
                if ok_ex:
                    # This fix still passes the example tests; keep it as a fallback.
                    best = cand
                msgs.append({"role": "assistant", "content": reply})
                msgs.append({"role": "user", "content":
                    "Still failing edge-case tests. Error/output:\n```\n" + d2 +
                    "\n```\nPlease fix and reply with the complete corrected solution in a single ```python code block."})
            # Return the best known solution that at least passes the example tests.
            return best
    return code
