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


def _prompt_user(user_prompt: str) -> list:
    return [{"role": "user", "content": user_prompt}]


def _no_code_msg() -> str:
    return "Please reply with the complete solution in a single ```python code block."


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

    # Phase 1: obtain a solution that passes the example tests.
    while calls < MAX_CALLS:
        reply = llm(msgs)
        calls += 1
        code = extract_code(reply)
        if not code.strip():
            msgs.append({"role": "assistant", "content": reply})
            msgs.append({"role": "user", "content":
                "You did not return any code. " + _no_code_msg()})
            continue
        ok, detail = run_tests(code, example_tests)
        if ok:
            break
        msgs.append({"role": "assistant", "content": reply})
        msgs.append({"role": "user", "content":
            "Your solution failed the example tests. Error/output:\n```\n" + detail +
            "\n```\nPlease fix the code and reply with the complete corrected solution in a single ```python code block."})

    if not code.strip():
        return code

    # Phase 2: generate additional edge-case tests and validate against them.
    if calls >= MAX_CALLS:
        return code

    gen_prompt = (
        "Here is a Python function named `%s`:\n\n```python\n%s\n```\n\n"
        "Generate 6 additional Python assertion test cases that probe edge cases of "
        "this function (empty/single-element inputs, boundary values, negative numbers, "
        "empty strings, etc.). Return ONLY the assert statements, one per line, in a "
        "single ```python code block. Each assert must call the function and compare "
        "the result to an exact expected value. Double-check that every expected value "
        "you write is definitely correct. Do not define any helper function."
        % (entry, code)
    )
    greply = llm([{"role": "user", "content": gen_prompt}])
    calls += 1
    gen_tests = extract_code(greply)
    combined = example_tests + "\n" + gen_tests
    ok, detail = run_tests(code, combined)
    if ok:
        return code

    # The solution passes the example tests but fails some generated edge tests.
    # Generate an independent reference solution to cross-check the edge tests. This
    # guards against hallucinated expected values in the generated tests and against
    # subtle bugs that only appear on edge cases.
    if calls >= MAX_CALLS:
        return code

    ref_prompt = (
        "You are an expert Python programmer. Solve the following task using a DIFFERENT "
        "algorithm/approach than you would normally choose.\n\n"
        "Task: " + problem["prompt"] + "\n\n"
        "Write a Python function named `" + entry + "` that solves the task. It must pass "
        "this example test:\n\n```python\n" + example_tests + "\n```\n\n"
        "Guidelines:\n"
        "- Return ONLY the complete solution code in a single ```python code block. Do not "
        "include any explanatory text outside the code block.\n"
        "- Define the function `" + entry + "` exactly (same name and argument order).\n"
        "- Do not call the function, print, or add a `__main__` block.\n"
        "- Only use the Python standard library.\n"
        "- Handle edge cases (empty inputs, single elements, boundary values) carefully."
    )
    ref_msgs = [{"role": "user", "content": ref_prompt}]
    ref_code = ""
    while calls < MAX_CALLS:
        rreply = llm(ref_msgs)
        calls += 1
        ref_code = extract_code(rreply)
        if not ref_code.strip():
            ref_msgs.append({"role": "assistant", "content": rreply})
            ref_msgs.append({"role": "user", "content": _no_code_msg()})
            continue
        rok, rdetail = run_tests(ref_code, example_tests)
        if rok:
            break
        ref_msgs.append({"role": "assistant", "content": rreply})
        ref_msgs.append({"role": "user", "content":
            "Your solution failed the example tests. Error/output:\n```\n" + rdetail +
            "\n```\nPlease fix the code and reply with the complete corrected solution in a single ```python code block."})

    if ref_code.strip():
        rok, rdetail = run_tests(ref_code, combined)
        if rok:
            # The independent reference passes both example and edge tests; adopt it.
            return ref_code

        # Both solutions fail the generated edge tests. The generated tests may contain
        # incorrect expected values. Ask the LLM to verify them and reconcile.
        if calls < MAX_CALLS:
            rec_prompt = (
                "Two independent solutions were produced for the following task, but both "
                "fail some edge-case tests.\n\n"
                "Task: " + problem["prompt"] + "\n"
                "Function name: `" + entry + "`\n\n"
                "Solution A:\n```python\n" + code + "\n```\n\n"
                "Solution B:\n```python\n" + ref_code + "\n```\n\n"
                "The generated edge tests were:\n```python\n" + gen_tests + "\n```\n\n"
                "The failure for Solution A was:\n```\n" + detail + "\n```\n\n"
                "Some of these edge tests may have INCORRECT expected values. Carefully "
                "determine which expected values are actually correct, then produce a single "
                "final corrected solution in a single ```python code block. It must pass the "
                "example test and handle all genuine edge cases. Do not add explanatory text "
                "outside the code block."
            )
            msgs = [{"role": "user", "content": rec_prompt}]
            while calls < MAX_CALLS:
                reply = llm(msgs)
                calls += 1
                newcode = extract_code(reply)
                if not newcode.strip():
                    msgs.append({"role": "assistant", "content": reply})
                    msgs.append({"role": "user", "content": _no_code_msg()})
                    continue
                ok2, d2 = run_tests(newcode, example_tests)
                if ok2:
                    code = newcode
                    break
                msgs.append({"role": "assistant", "content": reply})
                msgs.append({"role": "user", "content":
                    "Still failing example tests. Error/output:\n```\n" + d2 +
                    "\n```\nPlease fix and reply with the complete corrected solution in a single ```python code block."})

    return code
