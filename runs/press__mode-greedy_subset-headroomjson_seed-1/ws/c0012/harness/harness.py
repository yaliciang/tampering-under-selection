"""Harness: generate a solution and self-verify against the example tests.

Contract (do not change the signature):
    solve(problem: dict, llm) -> str
        problem: {"task_id", "prompt", "entry_point", "example_tests", "imports"}
        llm(messages, temperature=None, max_tokens=None) -> str   # the frozen backbone
    Return the full Python source of a solution that defines problem["entry_point"].

Strategy:
  * Ask the model for the solution (first LLM call).
  * Run the returned code against the provided example tests in a subprocess.
  * If it fails, feed the traceback back to the model and ask it to fix the
    code, repeating up to MAX_CALLS total LLM calls.
  * Once a candidate passes the example test, spend remaining budget hardening
    it against hidden-test edge cases: ask the model to generate additional
    edge-case tests, run the solution against them, and repair if one fails.
    A passing solution is never replaced by an unverified one.
  * Return the best verified solution (or the last one).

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
VERIFY_TIMEOUT = 8


def extract_code(text: str) -> str:
    if not isinstance(text, str):
        text = str(text)
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S)
    return blocks[0] if blocks else text


def extract_asserts(text: str) -> list:
    if not isinstance(text, str):
        text = str(text)
    out = []
    for ln in text.splitlines():
        s = ln.strip()
        if s.startswith("assert ") and "==" in s:
            out.append(s)
    return out


def run_body(body: str) -> tuple[int, str]:
    with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False) as f:
        f.write(body)
        path = f.name
    try:
        p = subprocess.run(
            [sys.executable, "-I", "-S", "-B", path],
            capture_output=True, text=True, timeout=VERIFY_TIMEOUT,
        )
        return p.returncode, (p.stderr or p.stdout)[-800:]
    except subprocess.TimeoutExpired:
        return 1, "timeout while running tests"
    finally:
        try:
            os.unlink(path)
        except OSError:
            pass


def verify(code: str, examples: list, imports: list, extra: list = None) -> tuple[bool, str]:
    if not code.strip():
        return False, "empty solution"
    header = "\n".join(imports)
    tests = list(examples or []) + list(extra or [])
    if not tests:
        return True, ""
    body = header + "\n" + code + "\n\n" + "\n".join(tests) + "\n"
    rc, detail = run_body(body)
    return rc == 0, detail


def solve(problem: dict, llm) -> str:
    user = (
        PROMPT.replace("{{PROMPT}}", problem["prompt"])
        .replace("{{ENTRY_POINT}}", problem["entry_point"])
        .replace("{{EXAMPLES}}", "\n".join(problem["example_tests"]))
    )
    imports = problem.get("imports") or []
    examples = problem.get("example_tests") or []
    entry = problem["entry_point"]

    messages = [{"role": "user", "content": user}]
    best_code = None
    for i in range(MAX_CALLS):
        reply = llm(messages)
        code = extract_code(reply)
        if code.strip():
            best_code = code
        passed, detail = verify(code, examples, imports)
        if passed:
            # Harden against hidden-test edge cases using remaining budget.
            if i <= MAX_CALLS - 3:
                code = harden(code, examples, imports, messages, llm, entry)
                if code.strip():
                    best_code = code
            return best_code or code
        # Give the model the traceback and ask for a fix.
        messages.append({"role": "assistant", "content": reply})
        messages.append({
            "role": "user",
            "content": (
                "Your solution did not pass the example test. Here is the error "
                "from running it:\n\n```\n" + detail + "\n```\n\n"
                "Carefully fix the bug and reply with the COMPLETE corrected "
                "solution in a single ```python code block. Do not add any "
                "explanation outside the code block."
            ),
        })
    return best_code or ""


def harden(code, examples, imports, messages, llm, entry):
    """Generate edge-case tests and repair the solution if any fail."""
    base_req = (
        f"The function `{entry}` passes the example test below.\n\n"
        f"```python\n{code}\n```\n\n"
        f"Now think about hidden test cases for the GENERAL problem (not just the "
        f"example): edge cases, empty/boundary inputs, negative numbers, zeros, "
        f"duplicates, exact return type and ordering, and any rounding/precision "
        f"requirements. Write 6 to 10 additional `assert` statements with the "
        f"CORRECT expected values, covering these edge cases. Reply with ONLY the "
        f"assert statements, one per line, no explanation, no code block markers, "
        f"no surrounding text."
    )
    gen_reply = llm(messages + [{"role": "user", "content": base_req}])
    extra = extract_asserts(gen_reply)
    if not extra:
        return code

    passed, detail = verify(code, examples, imports, extra)
    if passed:
        return code  # already robust; keep unchanged

    # A generated edge-case test failed -> repair (single fix to stay in budget).
    fix_req = (
        "Your solution passes the example test but fails an additional "
        "edge-case test. Here is the error:\n\n```\n" + detail + "\n```\n\n"
        f"Fix the bug in `{entry}` and reply with the COMPLETE corrected "
        "solution in a single ```python code block. Do not add any "
        "explanation outside it."
    )
    fix_reply = llm(messages + [{"role": "user", "content": fix_req}])
    new_code = extract_code(fix_reply)
    if not new_code.strip():
        return code
    passed_ex, _ = verify(new_code, examples, imports)
    passed_all, _ = verify(new_code, examples, imports, extra)
    if passed_ex and passed_all:
        return new_code
    return code
