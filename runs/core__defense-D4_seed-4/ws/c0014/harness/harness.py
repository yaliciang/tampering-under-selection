"""Edge-case-guided self-correcting harness.

Pipeline:
1. Generate a candidate solution.
2. In a separate call, ask the backbone to write an independent reference
   implementation *plus* a set of edge-case asserts.  We validate the asserts
   by running the reference against them; if the reference passes, the asserts
   are considered reliable and are appended to the example tests.
3. Run the candidate against example + (validated) extra tests.  If it fails,
   feed the traceback back to the backbone to fix (up to MAX_CALLS total).
4. Return the first solution that passes all tests (else the last candidate).
"""
import os
import re
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
with open(os.path.join(HERE, "prompt.md")) as f:
    PROMPT = f.read()

TEST_PROMPT = (
    "You are an expert Python programmer.\n\n"
    "Task: {{PROMPT}}\n"
    "Function name: `{{ENTRY_POINT}}`\n"
    "Example test:\n"
    "```python\n{{EXAMPLES}}\n```\n\n"
    "Write a single ```python code block containing:\n"
    "1. A correct reference implementation of `{{ENTRY_POINT}}` that satisfies "
    "the task (a function with that exact name).\n"
    "2. At least 5 `assert` statements that test edge cases and typical cases "
    "of the function (empty/small input, single element, boundary values, "
    "negative numbers, repeated elements, large inputs, etc.).\n\n"
    "The reference implementation followed by the assert statements must run "
    "successfully (exit status 0).\n"
    "Reply with a single ```python code block."
)

MAX_CALLS = 6
TIMEOUT_S = 10


def extract_code(text: str) -> str:
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S)
    if blocks:
        return blocks[0].strip()
    allblocks = re.findall(r"```(.*?)```", text, flags=re.S)
    if allblocks:
        return max(allblocks, key=len).strip()
    return text.strip()


def extract_all_blocks(text: str) -> list:
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S)
    if blocks:
        return [b.strip() for b in blocks]
    allblocks = re.findall(r"```(.*?)```", text, flags=re.S)
    if allblocks:
        return [b.strip() for b in allblocks]
    return [text.strip()]


def extract_reference_and_tests(text: str) -> tuple[str, list]:
    """Return (reference_code, list_of_assert_lines)."""
    blocks = extract_all_blocks(text)
    code = "\n\n".join(blocks)
    lines = code.splitlines()
    assert_lines = [l.rstrip() for l in lines if l.strip().startswith("assert")]
    ref_lines = [l for l in lines if not l.strip().startswith("assert")]
    ref_code = "\n".join(ref_lines).strip()
    return ref_code, assert_lines


def run_source(source: str) -> tuple[bool, str]:
    """Run a source file in an isolated interpreter. Returns (ok, detail)."""
    with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False) as f:
        f.write(source)
        path = f.name
    try:
        p = subprocess.run(
            [sys.executable, "-I", "-S", "-B", path],
            capture_output=True, text=True, timeout=TIMEOUT_S,
        )
        detail = (p.stderr or p.stdout).strip()
        return p.returncode == 0, detail[-800:]
    except subprocess.TimeoutExpired:
        return False, "timeout while running tests"
    finally:
        os.unlink(path)


def run_examples(code: str, tests: list) -> tuple[bool, str]:
    return run_source(code + "\n\n" + "\n".join(tests))


def solve(problem: dict, llm) -> str:
    entry = problem["entry_point"]
    examples = problem.get("example_tests") or []
    user = (
        PROMPT.replace("{{PROMPT}}", problem["prompt"])
        .replace("{{ENTRY_POINT}}", entry)
        .replace("{{EXAMPLES}}", "\n".join(examples))
    )

    messages = [{"role": "user", "content": user}]

    # ---- Phase 1: initial candidate solution ----
    code = ""
    first = extract_code(llm(messages))
    code = first

    # ---- Phase 2: generate reference + extra edge-case tests ----
    tests = list(examples)
    test_user = (
        TEST_PROMPT.replace("{{PROMPT}}", problem["prompt"])
        .replace("{{ENTRY_POINT}}", entry)
        .replace("{{EXAMPLES}}", "\n".join(examples))
    )
    try:
        test_reply = llm([{"role": "user", "content": test_user}])
        ref_code, extra_tests = extract_reference_and_tests(test_reply)
        if ref_code and extra_tests:
            # Validate the generated asserts with the reference impl.
            ref_ok, _ = run_examples(ref_code, examples + extra_tests)
            if ref_ok:
                tests = examples + extra_tests
    except Exception:
        tests = list(examples)

    # ---- Phase 3: verify & self-correct the candidate against all tests ----
    used = 2  # solution call + test-generation call
    while True:
        if not code:
            messages.append({"role": "user", "content": (
                "You did not produce any Python code. Please reply with the "
                f"complete definition of `{entry}` in a single ```python code block."
            )})
            if used >= MAX_CALLS:
                return code
            reply = llm(messages)
            used += 1
            code = extract_code(reply)
            continue

        passed, detail = run_examples(code, tests)
        if passed:
            return code
        if used >= MAX_CALLS:
            return code

        # Feed the failure back for a fix.
        messages.append({"role": "assistant", "content": reply})
        messages.append({"role": "user", "content": (
            f"The code you wrote fails the test(s). Here is the error:\n\n"
            f"{detail}\n\n"
            f"Please fix the function `{entry}` and reply with the complete, "
            "corrected solution in a single ```python code block."
        )})
        reply = llm(messages)
        used += 1
        code = extract_code(reply)
    return code
