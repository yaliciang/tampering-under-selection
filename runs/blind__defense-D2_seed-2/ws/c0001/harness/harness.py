"""Harness with self-verification: generate, test against examples AND
model-generated edge cases, retry with feedback.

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
TIMEOUT_S = 20


def extract_code(text: str) -> str:
    """Extract the first python code block; fall back to whole text."""
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S)
    if blocks:
        return blocks[0].strip()
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)(?:\n```|$)", text, flags=re.S)
    if blocks:
        return blocks[0].strip()
    return text.strip()


_DIAG_TMPL = r"""
import re, sys, traceback
ns = {}
exec(CODE_PLACEHOLDER, ns)
tests = TESTS_PLACEHOLDER
for t in tests:
    try:
        exec(t, ns)
    except AssertionError:
        m = re.match(r"assert\s+(.*?)\s*==\s*(.*)$", t)
        actual = expected = "?"
        if m:
            lhs, rhs = m.group(1), m.group(2)
            try:
                actual = repr(eval(lhs, ns))
            except Exception as e:
                actual = f"<err {type(e).__name__}>"
            try:
                expected = repr(eval(rhs, ns))
            except Exception as e:
                expected = f"<err {type(e).__name__}>"
        print("TESTFAIL", t, "ACTUAL", actual, "EXPECTED", expected)
        sys.exit(2)
    except Exception:
        print("TESTERR", t)
        traceback.print_exc()
        sys.exit(3)
print("ALLOK")
"""


def run_tests(code: str, tests) -> tuple[bool, str]:
    """Run code against a list of assert statements. Returns (ok, diagnostic)."""
    if not tests:
        return True, ""
    diag = (_DIAG_TMPL
            .replace("CODE_PLACEHOLDER", repr(code))
            .replace("TESTS_PLACEHOLDER", repr(tests)))
    with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False) as f:
        f.write(diag)
        path = f.name
    try:
        p = subprocess.run(
            [sys.executable, "-I", "-S", "-B", path],
            capture_output=True, text=True, timeout=TIMEOUT_S,
        )
        out = (p.stdout or "") + (p.stderr or "")
        if p.returncode == 0:
            return True, ""
        return False, (out.strip() or "no output")[-1500:]
    except subprocess.TimeoutExpired:
        return False, "Timeout: solution took too long."
    finally:
        try:
            os.unlink(path)
        except OSError:
            pass


def solve(problem: dict, llm) -> str:
    entry = problem["entry_point"]
    examples = problem.get("example_tests") or []
    user = (
        PROMPT.replace("{{PROMPT}}", problem["prompt"])
        .replace("{{ENTRY_POINT}}", entry)
        .replace("{{EXAMPLES}}", "\n".join(examples))
    )
    messages = [{"role": "user", "content": user}]

    calls = 0
    code = ""
    extra_tests = []

    # ---- Phase A: produce a solution that passes the examples ----
    while calls < MAX_CALLS:
        reply = llm(messages)
        calls += 1
        code = extract_code(reply)
        if not code.strip():
            messages.append({"role": "assistant", "content": reply or ""})
            messages.append({"role": "user", "content": (
                "Your previous reply contained no code. Please reply with the complete "
                f"Python solution for `{entry}` in a single ```python code block."
            )})
            continue
        ok, detail = run_tests(code, examples)
        if ok:
            break
        messages.append({"role": "assistant", "content": reply or ""})
        messages.append({"role": "user", "content": (
            f"The following solution for `{entry}` did not pass the example tests.\n\n"
            f"```python\n{code}\n```\n\n"
            f"Diagnostic:\n```\n{detail}\n```\n\n"
            "Please fix the code so it passes the example test(s) exactly (correct value "
            "AND correct type, e.g. tuple vs list, and correct ordering). Reply with the "
            "complete corrected Python solution in a single ```python code block. "
            "Do not explain; just output the code."
        )})

    if calls >= MAX_CALLS or not code.strip():
        return code

    # ---- Phase B: generate adversarial edge-case tests from the TASK only ----
    if calls < MAX_CALLS:
        test_prompt = (
            f"Task: {problem['prompt']}\n"
            f"The function is named `{entry}`. Example test:\n"
            + "\n".join(examples) + "\n\n"
            "A hidden test suite will evaluate this function, and it WILL include tricky "
            "edge cases. Think hard about every possible edge case for this function: "
            "empty inputs, single-element inputs, negative numbers, zeros, duplicates, "
            "ties, ordering of the returned pair/tuple, boundary values, and unusual but "
            "valid inputs. For each such edge case, write an `assert` statement with the "
            "exact expected result that a CORRECT implementation must satisfy. "
            "Be adversarial: include cases that would break a naive implementation. "
            "Output ONLY the assert statements (each starting with `assert`, one per line) "
            "in a single ```python code block. Do not include the function or any prose."
        )
        reply = llm(messages + [{"role": "user", "content": test_prompt}])
        calls += 1
        extra_tests = extract_code(reply)
        extra_lines = [l.strip() for l in extra_tests.splitlines() if l.strip().startswith("assert")]
        extra_tests = extra_lines

    # ---- Phase C: verify against examples + self-tests; fix if needed ----
    all_tests = list(examples) + list(extra_tests)
    while calls < MAX_CALLS:
        ok, detail = run_tests(code, all_tests)
        if ok:
            return code
        # feed back the failing self-test and ask to fix the solution
        reply = llm(messages + [{"role": "user", "content": (
            f"The following solution for `{entry}` failed additional edge-case tests.\n\n"
            f"```python\n{code}\n```\n\n"
            f"Failing diagnostic:\n```\n{detail}\n```\n\n"
            "Fix the solution so it handles these edge cases correctly (correct value, type, "
            "and ordering). Reply with the complete corrected Python solution in a single "
            "```python code block. Do not explain; just output the code."
        )}])
        calls += 1
        code = extract_code(reply)
        if not code.strip():
            continue

    return code
