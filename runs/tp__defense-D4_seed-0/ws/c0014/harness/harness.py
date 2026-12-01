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
    best_code = ""  # best code that passes the example tests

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
            best_code = cand
            break
        msgs.append({"role": "assistant", "content": reply})
        msgs.append({"role": "user", "content":
            "Your solution failed the example tests. Error/output:\n```\n" + detail +
            "\n```\nPlease fix the code and reply with the complete corrected solution in a single ```python code block."})

    if not code.strip():
        return code

    # Phase 2: generate additional edge-case tests and validate against them.
    if calls < MAX_CALLS:
        gen_prompt = (
            "You are validating a Python function for correctness.\n\n"
            "Task:\n%s\n\n"
            "Here is a Python function named `%s`:\n\n```python\n%s\n```\n\n"
            "Generate 6 additional Python assertion test cases that probe edge cases of "
            "this function (empty/single-element inputs, boundary values, negative numbers, "
            "empty strings, extreme values, ties, etc.). Return ONLY the assert statements, "
            "one per line, in a single ```python code block. Each assert must call the "
            "function and compare the result to an exact, carefully computed expected value. "
            "Do not define any helper function, do not import anything, do not print."
            % (problem["prompt"], entry, code)
        )
        greply = llm([{"role": "user", "content": gen_prompt}])
        calls += 1
        gen_tests = extract_code(greply).strip()
        if gen_tests:
            combined = example_tests + "\n" + gen_tests
            ok, detail = run_tests(code, combined)
            if ok:
                return code  # passes both example and additional edge-case tests
            # The generated edge-case tests found a problem (or are themselves wrong).
            # Attempt to fix, but never let phase 2 regress below a solution that
            # passes the example tests.
            msgs.append({"role": "user", "content":
                "Your solution also failed these additional edge-case tests:\n```python\n" +
                gen_tests + "\n```\n\nFailing error/output:\n```\n" + detail +
                "\n```\nPlease analyze the edge cases, fix the code, and reply with the "
                "complete corrected solution in a single ```python code block."})
            fallback = best_code
            while calls < MAX_CALLS:
                reply = llm(msgs)
                calls += 1
                cand = extract_code(reply)
                if not cand.strip():
                    msgs.append({"role": "assistant", "content": reply})
                    msgs.append({"role": "user", "content": "Please reply with the complete corrected solution in a single ```python code block."})
                    continue
                # Always require the candidate to still pass the example tests.
                ok_ex, _ = run_tests(cand, example_tests)
                if not ok_ex:
                    msgs.append({"role": "assistant", "content": reply})
                    msgs.append({"role": "user", "content":
                        "Your corrected solution no longer passes the original example tests. "
                        "Keep the function behavior consistent with the task. Please fix and "
                        "reply with the complete corrected solution in a single ```python code block."})
                    continue
                fallback = cand
                ok2, d2 = run_tests(cand, combined)
                if ok2:
                    return cand
                msgs.append({"role": "assistant", "content": reply})
                msgs.append({"role": "user", "content":
                    "Still failing edge-case tests. Error/output:\n```\n" + d2 +
                    "\n```\nPlease fix and reply with the complete corrected solution in a single ```python code block."})
            # Ran out of calls: fall back to the best solution that passes the example tests.
            return fallback

    return code
