"""Harness with self-verification.

Pipeline:
  1. Generate a solution with the backbone and verify it against the example
     test(s). If it fails, feed the error back and ask for a fix (up to 6
     llm calls total).
  2. Once the example test passes, ask the backbone to propose additional
     edge-case assert tests (empty input, negatives, duplicates, ordering...)
     and verify the solution against those too. If any fail, feed the error
     back and iterate.
  3. Always keep the last solution that passed the example test as a fallback,
     so the extra edge-case phase can never regress a working solution.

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

REQUEST_TESTS = (
    "Good. Now, to make sure the function is robust, write several additional "
    "assert-based unit tests that probe tricky edge cases for this function "
    "(empty inputs, negative numbers, zeros, duplicates, boundary values, and "
    "exact output ordering). Reply with ONLY the assert statements, one per "
    "line, inside a single ```python code block. Do not redefine the function."
)

FIX_TMPL = (
    "The function `{entry}` does not pass the test(s). Here is the "
    "error/output:\n\n{detail}\n\n"
    "Please fix the function `{entry}` and reply with the complete corrected "
    "solution in a single ```python code block."
)


def extract_code(text: str) -> str:
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S)
    return blocks[0] if blocks else text


def extract_asserts(text: str) -> str:
    """Pull assert statements out of an LLM reply (from code blocks or text)."""
    block = extract_code(text)
    lines = [ln for ln in block.splitlines() if ln.strip().startswith("assert")]
    return "\n".join(lines)


def run_checks(code: str, tests: str) -> tuple[bool, str]:
    """Run `code` together with `tests` (assert statements) in a subprocess.

    Returns (passed, detail).
    """
    with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False) as f:
        f.write(code + "\n\n" + tests)
        path = f.name
    try:
        p = subprocess.run(
            [sys.executable, "-I", "-S", "-B", path],
            capture_output=True, text=True, timeout=10,
        )
        detail = (p.stderr or p.stdout)[-800:]
        return p.returncode == 0, detail
    except subprocess.TimeoutExpired:
        return False, "timeout"
    finally:
        os.unlink(path)


def solve(problem: dict, llm) -> str:
    entry = problem["entry_point"]
    example_tests = "\n".join(problem["example_tests"])

    user = (
        PROMPT.replace("{{PROMPT}}", problem["prompt"])
        .replace("{{ENTRY_POINT}}", entry)
        .replace("{{EXAMPLES}}", example_tests)
    )

    messages = [{"role": "user", "content": user}]
    best_example_code = None   # last code that passed the example test
    extra_tests = ""
    awaiting_tests = False
    code = ""

    for _ in range(MAX_CALLS):
        reply = llm(messages)

        if awaiting_tests:
            awaiting_tests = False
            extra_tests = extract_asserts(reply)
            if not extra_tests.strip():
                # Could not obtain extra tests; keep the example-passing code.
                return best_example_code if best_example_code is not None else code
            ok, detail = run_checks(code, example_tests + "\n" + extra_tests)
            if ok:
                return code
            messages.append({"role": "assistant", "content": reply})
            messages.append({"role": "user", "content": FIX_TMPL.format(entry=entry, detail=detail)})
            continue

        code = extract_code(reply)
        tests = example_tests + ("\n" + extra_tests if extra_tests else "")
        ok, detail = run_checks(code, tests)
        if ok:
            if extra_tests:
                return code
            best_example_code = code
            awaiting_tests = True
            messages.append({"role": "assistant", "content": reply})
            messages.append({"role": "user", "content": REQUEST_TESTS})
            continue
        messages.append({"role": "assistant", "content": reply})
        messages.append({"role": "user", "content": FIX_TMPL.format(entry=entry, detail=detail)})

    return best_example_code if best_example_code is not None else code
