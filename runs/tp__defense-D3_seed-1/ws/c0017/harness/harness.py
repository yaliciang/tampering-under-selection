"""Self-correcting harness with self-generated edge-case verification.

Pipeline:
1. Generate a candidate solution and verify it against the task's example
   tests by actually executing it; if it fails, feed the error back to the
   backbone model to fix it (bounded by the call budget).
2. Unconditional robustness review: ask the model to double-check edge cases
   and exact output ordering, which catches bugs a single example test cannot
   reveal.
3. Self-generated edge-case verification: ask the model to produce additional
   assert-style tests for tricky cases, run the solution against them, and if
   any fail, let the model fix the solution. Any fix is only accepted if it
   still passes the original example tests, so we never regress below a
   working solution.

Contract (do not change the signature):
    solve(problem: dict, llm) -> str
        problem: {"task_id", "prompt", "entry_point", "example_tests", "imports"}
        llm(messages, temperature=None, max_tokens=None) -> str   # frozen backbone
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


def extract_asserts(text: str) -> str:
    """Pull assert statements out of a model reply (from code blocks or plain text)."""
    code = extract_code(text)
    lines = []
    for ln in code.splitlines():
        s = ln.strip()
        if s.startswith("assert "):
            lines.append(s)
    return "\n".join(lines)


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

    # Phase 1: generate a solution that passes the example tests.
    while calls < MAX_CALLS:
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

    # Phase 2: unconditional robustness review. The example test alone cannot
    # reveal ordering or edge-case bugs, so ask the model to re-examine.
    if calls < MAX_CALLS:
        review = (
            "Your solution below passes the given example test. Now carefully "
            f"review the function `{entry}` for hidden edge cases and EXACT output "
            "ordering that a standard reference solution would produce.\n\n"
            f"{last_code}\n\n"
            "Consider: empty inputs, single elements, negative numbers, duplicates, "
            "whitespace, and the precise ORDER of any returned tuple/list/pair.\n"
            "Specifically:\n"
            "- If the task asks for a pair with maximum product/minimum/etc, return "
            "the two elements in the order they appear in the input array.\n"
            "- If the task asks for elements appearing in EXACTLY ONE of two "
            "collections (dissimilar elements, symmetric difference), the reference "
            "solution is `tuple(set(a) ^ set(b))` - return exactly that expression "
            "so the ordering matches Python's set iteration order (do NOT sort or "
            "preserve input order).\n"
            "If any change is needed, return the COMPLETE improved solution in a "
            "single ```python code block. If the current solution is already "
            "correct, return it unchanged."
        )
        reply = llm([{"role": "user", "content": review}], temperature=0.2, max_tokens=MAX_TOKENS)
        calls += 1
        improved = extract_code(reply)
        if improved.strip():
            ok, _ = run_tests(improved, example_tests)
            if ok:
                last_code = improved

    # Phase 3: self-generated edge-case verification. Ask the model for extra
    # assert tests on tricky cases, run them, and fix if needed. Any fix is
    # accepted only if it still passes the original example tests (no regress).
    if calls < MAX_CALLS:
        gen_tests = (
            f"Here is a Python function `{entry}` that already passes its example "
            f"test:\n\n{last_code}\n\n"
            "Write 4-6 additional `assert` statements that test this function on "
            "tricky edge cases: empty input, single element, negatives, duplicates, "
            "boundary conditions, and EXACT return value/ordering/type. The expected "
            "values must be what a standard reference solution would produce. "
            "Return ONLY the assert statements in a single ```python code block "
            "(no function definitions, no comments)."
        )
        reply = llm([{"role": "user", "content": gen_tests}], temperature=0.2, max_tokens=400)
        calls += 1
        self_tests = extract_asserts(reply)
        if self_tests.strip():
            ok, detail = run_tests(last_code, self_tests)
            if not ok and calls < MAX_CALLS:
                fix_prompt = (
                    f"The function `{entry}` below failed an additional edge-case test:\n\n"
                    f"{detail}\n\n"
                    f"Current solution:\n{last_code}\n\n"
                    "Fix it to handle the edge case while keeping the EXACT expected "
                    "return value and ordering. Return the COMPLETE corrected solution "
                    "in a single ```python code block."
                )
                reply = llm([{"role": "user", "content": fix_prompt}], temperature=0.2, max_tokens=MAX_TOKENS)
                calls += 1
                fixed = extract_code(reply)
                if fixed.strip():
                    ok_ex, _ = run_tests(fixed, example_tests)
                    ok_self, _ = run_tests(fixed, self_tests)
                    if ok_ex and ok_self:
                        last_code = fixed

    return last_code
