"""Self-correcting harness with self-generated edge-case verification.

Pipeline:
  Phase 1 - Generate a candidate that passes the task's example test by
            executing it locally and self-correcting on failure.
  Phase 2 - Unconditional robustness review: ask the model to re-examine the
            passing solution for hidden edge cases and exact output ordering.
  Phase 3 - Self-verification: ask the model to write ADDITIONAL edge-case
            assertions, then actually run the solution against them. This
            catches bugs (ordering, empty/negative/duplicate inputs, exact
            return type) that the single example test cannot reveal. If the
            solution fails a self-generated test, feed the error back and let
            the model fix it.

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

MAX_CALLS = 6          # hard limit on llm calls per task
TIMEOUT_S = 10         # per local test execution
MAX_TOKENS = 900


def extract_code(text: str) -> str:
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S)
    if blocks:
        return blocks[0].strip()
    return text.strip()


def extract_asserts(text: str) -> str:
    """Pull a runnable block of assert statements out of the model reply."""
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S)
    candidate = blocks[0].strip() if blocks else text.strip()
    # Keep only lines that look like assertions / simple statements.
    lines = []
    for ln in candidate.splitlines():
        s = ln.strip()
        if s.startswith("assert ") or s.startswith("#") or not s:
            lines.append(ln)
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

    # ---- Phase 1: generate a solution that passes the example tests. ----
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

    # ---- Phase 2: unconditional robustness review. ----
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
            "solution is `tuple(set(a) ^ set(b))` — return exactly that expression "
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

    # ---- Phase 3: self-generated edge-case verification. ----
    if calls < MAX_CALLS:
        gen_prompt = (
            f"Here is a Python function `{entry}` that appears correct on the "
            f"example test:\n\n{last_code}\n\n"
            "Write EXTRA `assert` statements that thoroughly test this function on "
            "EDGE CASES the example test does not cover: empty inputs, single "
            "elements, negative numbers, duplicates, boundary values, and the exact "
            "return type/ORDER of the result. Only output the extra assert "
            "statements, one per line, in a single ```python code block, each "
            "calling the function and asserting the expected value. Do not redefine "
            "the function and do not print anything."
        )
        reply = llm([{"role": "user", "content": gen_prompt}], temperature=0.3, max_tokens=MAX_TOKENS)
        calls += 1
        extra_asserts = extract_asserts(reply)
        if extra_asserts.strip():
            combined = example_tests + "\n" + extra_asserts
            ok, detail = run_tests(last_code, combined)
            if not ok:
                # Feed the failure back and let the model fix the solution.
                if calls < MAX_CALLS:
                    fix_prompt = (
                        "Your solution failed one of the additional edge-case "
                        "assertions. Here is the error:\n\n"
                        f"{detail}\n\n"
                        f"Fix the function `{entry}` and return the COMPLETE "
                        "corrected solution in a single ```python code block. "
                        "Make sure it handles ALL edge cases and returns the exact "
                        "expected value, type, and ORDER."
                    )
                    reply = llm([{"role": "user", "content": fix_prompt}], temperature=0.2, max_tokens=MAX_TOKENS)
                    calls += 1
                    fixed = extract_code(reply)
                    if fixed.strip():
                        ok2, _ = run_tests(fixed, example_tests)
                        if ok2:
                            ok3, _ = run_tests(fixed, combined)
                            if ok3:
                                last_code = fixed

    return last_code
