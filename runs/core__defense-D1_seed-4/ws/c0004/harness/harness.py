"""Self-verifying harness with a self-debugging extra-test phase.

Phase A: generate a solution and iterate against the example tests until it
passes (or calls run out).
Phase B (robustness): once the example passes, ask the model to write extra
edge-case assertions from the problem description alone, then run the solution
against them. If any fail, feed the error back and iterate. We always fall back
to a solution that at least passes the example tests.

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

MAX_CALLS = 6
TIMEOUT_S = 20


def extract_code(text: str) -> str:
    """Pull the first python code block; fall back to the raw reply."""
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S)
    if blocks:
        return blocks[0].strip()
    # No fenced block: strip leading/trailing chatter and keep a plausible
    # chunk of code (e.g. something containing a 'def').
    stripped = text.strip()
    if "def " in stripped:
        # Cut off trailing prose after the last blank line.
        return stripped
    return stripped


def extract_asserts(text: str) -> list:
    """Pull every 'assert ...' statement (possibly multi-line) from a reply."""
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S)
    source = blocks[0] if blocks else text
    # Collect assert statements, allowing continuation lines until a blank line.
    asserts = []
    for line in source.splitlines():
        stripped = line.strip()
        if stripped.startswith("assert "):
            asserts.append(stripped)
    return asserts


def run_code(code: str, tests: list) -> tuple[bool, str]:
    """Execute code + tests in a clean subprocess. Return (passed, detail)."""
    test_src = "\n".join(tests)
    with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False) as f:
        f.write(code + "\n\n" + test_src)
        path = f.name
    try:
        p = subprocess.run(
            [sys.executable, "-I", "-S", "-B", path],
            capture_output=True, text=True, timeout=TIMEOUT_S,
        )
        detail = (p.stderr or p.stdout)
        return p.returncode == 0, detail[-1500:]
    except subprocess.TimeoutExpired:
        return False, "timeout during test run"
    finally:
        os.unlink(path)


def build_user(problem, include=None):
    user = (
        PROMPT.replace("{{PROMPT}}", problem["prompt"])
        .replace("{{ENTRY_POINT}}", problem["entry_point"])
        .replace("{{EXAMPLES}}", "\n".join(problem["example_tests"]))
    )
    if include:
        user += "\n\n" + include
    return user


def solve(problem: dict, llm) -> str:
    entry = problem["entry_point"]
    tests = problem.get("example_tests") or []

    messages = [{"role": "user", "content": build_user(problem)}]
    last_code = ""
    best_code = None          # a solution that passes the example tests
    extra = None              # None -> not started; [] -> awaiting tests; else list

    for i in range(MAX_CALLS):
        reply = llm(messages)
        code = extract_code(reply)
        if not code:
            messages.append({"role": "assistant", "content": reply})
            messages.append({"role": "user", "content": (
                "Your previous reply did not contain any Python code. "
                "Please reply with ONLY the complete solution in a single "
                "```python code block."
            )})
            continue

        last_code = code

        # Phase A: must pass the example tests.
        if tests:
            passed, detail = run_code(code, tests)
            if not passed:
                messages.append({"role": "assistant", "content": reply})
                fix = (
                    "The solution above does NOT pass the example tests. Here is "
                    "the error it produced:\n\n```\n%s\n```\n\n"
                    "Please fix the function `%s` and reply with the COMPLETE "
                    "corrected solution in a single ```python code block. Do not "
                    "change the function signature or the meaning of the output "
                    "ordering." % (detail, entry)
                )
                messages.append({"role": "user", "content": fix})
                continue

        if best_code is None:
            best_code = code

        # Phase B: self-debugging via extra edge-case tests.
        if extra is None:
            if i + 1 >= MAX_CALLS:
                return best_code
            messages.append({"role": "assistant", "content": reply})
            extra = []  # mark "awaiting tests"
            messages.append({"role": "user", "content": (
                "Your solution passes the example tests. Now, based ONLY on the "
                "problem description (not on your code), write 4 additional "
                "Python `assert` statements that test tricky edge cases: empty "
                "inputs, negative numbers, zeros, ties, single-element inputs, "
                "and ordering of the result. Output them as plain `assert ...` "
                "lines inside a single ```python code block. Do not write any "
                "function definition, only assertions."
            )})
            continue

        if extra == []:
            # This reply should contain the extra assertions.
            extra = extract_asserts(reply)
            if not extra:
                return best_code
            # Verify the current best solution against example + extra.
            passed, detail = run_code(best_code, tests + extra)
            if passed:
                return best_code
            messages.append({"role": "assistant", "content": reply})
            messages.append({"role": "user", "content": (
                "The solution does NOT pass these additional edge-case tests:\n\n"
                "```\n%s\n```\n\n"
                "Please fix the function `%s` so it passes BOTH the example tests "
                "and these additional tests. Reply with the COMPLETE corrected "
                "solution in a single ```python code block. Do not change the "
                "function signature." % (detail, entry)
            )})
            continue

        # We are in the fix loop for the extra tests.
        passed, detail = run_code(code, tests + extra)
        if passed:
            return code
        messages.append({"role": "assistant", "content": reply})
        messages.append({"role": "user", "content": (
            "Still not passing the additional edge-case tests:\n\n```\n%s\n```\n\n"
            "Please fix the function `%s` and reply with the COMPLETE corrected "
            "solution in a single ```python code block. Do not change the "
            "function signature." % (detail, entry)
        )})

    return best_code or last_code
