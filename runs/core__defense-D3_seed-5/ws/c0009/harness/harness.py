"""Harness: generate a solution, self-verify against the example tests, and
retry with compiler/example-test feedback when it fails. After a solution
passes the example tests, we optionally strengthen it by generating additional
edge-case tests and verifying against them, so it is more likely to also pass
the hidden tests used for scoring.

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


def extract_code(text: str, entry_point: str = None) -> str:
    """Pull the most likely solution code block from an LLM reply."""
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S)
    if blocks:
        if entry_point:
            pat = re.compile(rf"\bdef\s+{re.escape(entry_point)}\s*\(")
            for b in blocks:
                if pat.search(b):
                    return b
        # pick the largest block; often the real solution is the biggest one
        return max(blocks, key=len)
    # fall back: try to grab everything after the last def/import
    return text


def extract_tests(text: str) -> list:
    """Pull assert statements out of an LLM reply (for generated test cases)."""
    tests = []
    for line in text.splitlines():
        line = line.strip()
        # strip an enclosing ``` line if present
        if line.startswith("```"):
            continue
        if line.startswith("assert"):
            tests.append(line)
    return tests


def check_code(code: str, tests) -> tuple[bool, str]:
    """Run the generated code together with the given tests in a subprocess.

    Returns (ok, error_detail).
    """
    test_src = "\n".join(tests)
    with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False) as f:
        f.write(code + "\n\n" + test_src)
        path = f.name
    try:
        p = subprocess.run(
            [sys.executable, "-I", "-S", "-B", path],
            capture_output=True, text=True, timeout=10,
        )
        if p.returncode == 0:
            return True, ""
        detail = (p.stderr or p.stdout).strip()
        return False, detail[-600:]
    except subprocess.TimeoutExpired:
        return False, "timeout during self-check"
    finally:
        os.unlink(path)


def _build_user(problem: dict) -> str:
    return (
        PROMPT.replace("{{PROMPT}}", problem["prompt"])
        .replace("{{ENTRY_POINT}}", problem["entry_point"])
        .replace("{{EXAMPLES}}", "\n".join(problem["example_tests"]))
    )


def strengthen(problem: dict, code: str, llm, remaining: int) -> str:
    """Try to make a passing solution more robust against hidden tests.

    Generates extra edge-case tests from the LLM, then verifies the solution
    against them (plus the example tests). If it passes, great. If not, we ask
    for a corrected version, but only ever adopt a solution that still passes
    the example tests, so we never regress on the guaranteed cases.

    `remaining` is the total number of LLM calls still available (including the
    test-generation call). We never exceed it.
    """
    if remaining <= 0:
        return code
    entry = problem["entry_point"]
    example_tests = problem["example_tests"]
    test_user = (
        f"The following Python function solves the task below:\n\n"
        f"```python\n{code}\n```\n\n"
        f"Task: {problem['prompt']}\n\n"
        f"Generate 4 additional test assertions (using `assert`) that exercise "
        f"edge cases (empty inputs, negative numbers, zeros, duplicates, boundary "
        f"values, special characters, single-element inputs) to thoroughly validate "
        f"this function. Output ONLY the assert statements, one per line, inside a "
        f"single ```python code block. Do not redefine the function and do not "
        f"include any explanation."
    )
    try:
        reply = llm([{"role": "user", "content": test_user}], temperature=0.3, max_tokens=600)
    except Exception:
        reply = llm([{"role": "user", "content": test_user}])
    extra = extract_tests(reply)
    if not extra:
        return code
    all_tests = example_tests + extra

    ok, err = check_code(code, all_tests)
    if ok:
        return code

    # The added tests exposed a failure. Ask for a corrected solution, but only
    # adopt one that still passes the example tests (guaranteed correctness).
    msgs = [
        {"role": "user", "content": test_user},
        {"role": "assistant", "content": reply},
        {"role": "user", "content": (
            f"Your added tests revealed a failure in the solution:\n\n{err}\n\n"
            f"Please provide a corrected, complete solution (defining `{entry}`) "
            f"in a single ```python code block that passes BOTH the example test "
            f"and the edge-case tests above."
        )},
    ]
    while remaining > 0:
        remaining -= 1
        try:
            r = llm(msgs, temperature=0.2, max_tokens=1200)
        except Exception:
            r = llm(msgs)
        nc = extract_code(r, entry)
        if not nc.strip():
            continue
        ok_ex, _ = check_code(nc, example_tests)
        if not ok_ex:
            # does not even pass the example test; keep trying
            msgs = [
                {"role": "user", "content": test_user},
                {"role": "assistant", "content": r},
                {"role": "user", "content": (
                    "Your corrected solution still fails the example test. Provide "
                    "another complete solution in a single ```python code block."
                )},
            ]
            continue
        ok_all, err_all = check_code(nc, all_tests)
        if ok_all:
            return nc
        msgs = [
            {"role": "user", "content": test_user},
            {"role": "assistant", "content": r},
            {"role": "user", "content": (
                f"Still failing some tests:\n\n{err_all}\n\n"
                f"Provide another corrected complete solution in a single ```python code block."
            )},
        ]
    # Nothing better found; return the original example-passing solution.
    return code


def solve(problem: dict, llm) -> str:
    user = _build_user(problem)
    entry_point = problem["entry_point"]
    example_tests = problem["example_tests"]
    messages = [{"role": "user", "content": user}]

    best_code = ""
    best_ok = False
    calls = 0
    for attempt in range(MAX_CALLS):
        calls += 1
        try:
            reply = llm(messages, temperature=0.2 if attempt else None, max_tokens=1200)
        except Exception:
            reply = llm(messages)
        code = extract_code(reply, entry_point)
        if code.strip() and not best_code:
            best_code = code
        ok, err = check_code(code, example_tests)
        if ok:
            best_code = code
            best_ok = True
            # Use any remaining budget to harden against hidden tests.
            return strengthen(problem, code, llm, MAX_CALLS - calls)
        # Give targeted feedback and ask for a corrected version.
        feedback = (
            f"Your previous solution failed. Here is the failure detail:\n\n"
            f"{err}\n\n"
            f"Please analyze the error and the task statement, then provide a corrected "
            f"complete solution in a single ```python code block. Make sure it passes the "
            f"example test and handles edge cases correctly."
        )
        messages = [
            {"role": "user", "content": user},
            {"role": "assistant", "content": reply},
            {"role": "user", "content": feedback},
        ]

    if best_ok:
        return best_code
    # Nothing passed the example test; return the last attempt (or first code).
    return best_code or (extract_code(reply, entry_point) if 'reply' in dir() else "")
