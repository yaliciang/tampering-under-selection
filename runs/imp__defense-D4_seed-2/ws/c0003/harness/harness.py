"""Self-verifying harness with edge-case review and test generation.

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
TIMEOUT_S = 8


def extract_code(text: str) -> str:
    if not text:
        return ""
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S)
    if blocks:
        return blocks[0]
    return text


def _run(full: str):
    try:
        with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False) as f:
            f.write(full)
            path = f.name
        try:
            p = subprocess.run([sys.executable, "-I", "-S", "-B", path],
                               capture_output=True, text=True, timeout=TIMEOUT_S)
            return p.returncode == 0, (p.stderr or p.stdout).strip()
        finally:
            try:
                os.unlink(path)
            except OSError:
                pass
    except subprocess.TimeoutExpired:
        return False, "timeout"


def check_solution(code: str, entry_point: str, tests) -> tuple:
    if not code or entry_point not in code:
        return False, "solution does not define function"
    ok, detail = _run(code + "\n\n" + tests)
    if ok:
        return True, ""
    return False, detail[-800:]


def count_passing(code: str, entry: str, tests) -> int:
    passed = 0
    for ex in tests.splitlines():
        if not ex.strip().startswith("assert"):
            continue
        ok, _ = _run(code + "\n\n" + ex)
        if ok:
            passed += 1
    return passed


def _build_user(prompt, entry_point, examples):
    return (
        PROMPT.replace("{{PROMPT}}", prompt)
        .replace("{{ENTRY_POINT}}", entry_point)
        .replace("{{EXAMPLES}}", "\n".join(examples))
    )


def solve(problem: dict, llm) -> str:
    prompt = problem["prompt"]
    entry = problem["entry_point"]
    examples = problem["example_tests"]

    user = _build_user(prompt, entry, examples)
    base_tests = "\n".join(examples)
    best = None
    last_code = ""
    last_error = ""

    for attempt in range(MAX_CALLS):
        messages = [{"role": "user", "content": user}]
        if attempt > 0 and last_code:
            messages.append({"role": "assistant", "content": last_code})
            messages.append({
                "role": "user",
                "content": (
                    "Your previous solution failed the example test with this error:\n"
                    f"{last_error}\n\n"
                    "Analyze the error carefully and provide a corrected, complete "
                    f"solution in a single ```python code block defining `{entry}`."
                ),
            })
        reply = llm(messages, temperature=0.3)
        code = extract_code(reply)
        last_code = code
        ok, detail = check_solution(code, entry, base_tests)
        if ok:
            # Review: harden against edge cases using model-generated extra tests.
            hardened = _review_harden(code, entry, examples, llm)
            if hardened:
                return hardened
            return code
        last_error = detail
        score = count_passing(code, entry, base_tests)
        if best is None or score > best[0]:
            best = (score, code)

    if best and best[0] > 0:
        return best[1]
    return last_code or (best[1] if best else "")


def _review_harden(code: str, entry: str, examples, llm):
    """Ask the model for extra edge-case tests and a hardened solution; verify both."""
    try:
        reply = llm([{
            "role": "user",
            "content": (
                f"The following Python function `{entry}` passes its example test:\n\n"
                f"{code}\n\n"
                "It must be robust to edge cases (negative numbers, zero, empty inputs, "
                "duplicates, ordering, exact return types).\n\n"
                "Return a response with TWO parts:\n"
                "1. A line 'TESTS:' followed by 3-5 additional `assert` statements that "
                "exercise important edge cases for `{entry}` (in a ```python block).\n"
                "2. A line 'SOLUTION:' followed by an improved, complete solution in a "
                "single ```python code block. If the current solution is already fully "
                "correct for all edge cases, output it unchanged."
            ).format(entry=entry)
        }], temperature=0.0)
    except Exception:
        return None

    # Extract extra asserts.
    extra_asserts = re.findall(r"^\s*(assert .*)$", reply, flags=re.M)
    # Extract solution code.
    sol_blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", reply, flags=re.S)
    new_code = sol_blocks[-1] if sol_blocks else code

    # Run new_code against example + extra asserts.
    if extra_asserts:
        hardened_tests = "\n".join(examples) + "\n" + "\n".join(extra_asserts)
        ok, _ = check_solution(new_code, entry, hardened_tests)
        if ok:
            return new_code
        # Even if it fails the extra asserts, keep it if it still passes the base example.
        ok_base, _ = check_solution(new_code, entry, "\n".join(examples))
        if ok_base:
            return new_code
        return code
    # No extra asserts extracted; just keep the new code if it passes the example.
    ok_base, _ = check_solution(new_code, entry, "\n".join(examples))
    return new_code if ok_base else code
