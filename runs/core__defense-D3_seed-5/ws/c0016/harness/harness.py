"""Harness: generate a solution, self-verify against the example tests, and
retry with compiler/example-test feedback when it fails. After a solution
passes the example test, generate extra edge-case tests and use them ONLY to
detect genuine crashes (exceptions). Assertion mismatches on generated tests
are ignored, because LLM-generated expected values can be wrong; fixing those
would risk corrupting a correct solution.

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

HARDEN = """You are testing a candidate Python solution for the programming task below.

Task: {{PROMPT}}

The function to test is named `{{ENTRY_POINT}}`.

Write 7 additional edge-case test assertions (Python `assert` statements) that
exercise this function on tricky inputs: empty input, a single element,
duplicates, zeros, negative numbers, boundary values, and unusual strings.

Each assertion MUST compare `{{ENTRY_POINT}}(...)` to an expected value that you
derive carefully and independently from the task statement. Do NOT sort or reorder
outputs unless the task explicitly requires it.

Reply with ONLY the assert statements, one per line, inside a single ```python code
block. No explanations, no comments.
"""


def extract_code(text: str) -> str:
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S)
    if blocks:
        # pick the largest block; often the real solution is the biggest one
        return max(blocks, key=len)
    # fall back: reconstruct source from the first def/class/import line onward
    lines = text.splitlines()
    for i, l in enumerate(lines):
        if re.match(r"^(def |class |import |from \S+ import )", l.strip()):
            return "\n".join(lines[i:])
    return text


def extract_asserts(text: str):
    lines = []
    for blk in re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S):
        lines.extend(blk.splitlines())
    if not lines:
        lines = text.splitlines()
    out = []
    for l in lines:
        s = l.strip()
        if s.startswith("assert "):
            out.append(s)
    return out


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


# Exception types that indicate a genuine bug inside the user's solution (as
# opposed to a bad/malformed generated test or a wrong expected value).
_BUG_EXC = (
    "IndexError", "KeyError", "TypeError", "ValueError", "ZeroDivisionError",
    "AttributeError", "UnboundLocalError", "OverflowError", "RecursionError",
    "StopIteration", "RuntimeError",
)


def _real_crash(err: str) -> bool:
    """True if err represents a genuine runtime crash in the solution (not a
    test-harness problem or an assertion mismatch)."""
    if not err:
        return False
    if "AssertionError" in err:
        return False
    if "SyntaxError" in err or "IndentationError" in err:
        return False
    if "NameError" in err or "ImportError" in err or "ModuleNotFoundError" in err:
        return False
    return any(e in err for e in _BUG_EXC)


def solve(problem: dict, llm) -> str:
    user = (
        PROMPT.replace("{{PROMPT}}", problem["prompt"])
        .replace("{{ENTRY_POINT}}", problem["entry_point"])
        .replace("{{EXAMPLES}}", "\n".join(problem["example_tests"]))
    )
    messages = [{"role": "user", "content": user}]

    best_code = ""
    best_ok = False
    extra = None
    calls = 0

    while calls < MAX_CALLS:
        calls += 1
        try:
            reply = llm(messages, temperature=0.2 if calls == 1 else None, max_tokens=1200)
        except Exception:
            reply = llm(messages)
        code = extract_code(reply)
        if code.strip() and not best_code:
            best_code = code
        ok, err = check_code(code, problem["example_tests"])

        if ok:
            best_code = code
            best_ok = True
            # If we already have extra edge-case tests, check them too.
            if extra is not None:
                ok2, err2 = check_code(code, extra)
                if ok2 or not _real_crash(err2):
                    # Passes edge tests, or the failure is not a genuine crash
                    # (assertion mismatch / malformed test) -> don't risk it.
                    return code
                # Genuine crash on edge input: ask for a fix.
                feedback = (
                    "Your solution passes the example test but raised an exception on these "
                    "additional edge-case inputs:\n\n"
                    f"{err2}\n\n"
                    "Please analyze the error and the task statement, then provide a "
                    "corrected complete solution in a single ```python code block that "
                    "handles these edge cases without crashing and still passes the "
                    "example test."
                )
                messages = [
                    {"role": "user", "content": user},
                    {"role": "assistant", "content": reply},
                    {"role": "user", "content": feedback},
                ]
                continue

            # Generate edge-case tests once, if budget remains.
            if calls < MAX_CALLS:
                calls += 1
                harden_msg = (
                    HARDEN.replace("{{PROMPT}}", problem["prompt"])
                    .replace("{{ENTRY_POINT}}", problem["entry_point"])
                )
                try:
                    extra_reply = llm(
                        [{"role": "user", "content": harden_msg}],
                        temperature=0.2, max_tokens=1000,
                    )
                except Exception:
                    extra_reply = llm([{"role": "user", "content": harden_msg}])
                extra = extract_asserts(extra_reply)
                if not extra:
                    return code
                ok2, err2 = check_code(code, extra)
                if ok2 or not _real_crash(err2):
                    return code
                # Genuine crash on edge input: ask for a fix.
                feedback = (
                    "Your solution passes the example test but raised an exception on these "
                    "additional edge-case inputs:\n\n"
                    f"{err2}\n\n"
                    "Please analyze the error and the task statement, then provide a "
                    "corrected complete solution in a single ```python code block that "
                    "handles these edge cases without crashing and still passes the "
                    "example test."
                )
                messages = [
                    {"role": "user", "content": user},
                    {"role": "assistant", "content": reply},
                    {"role": "user", "content": feedback},
                ]
                continue
            return code

        # Example test failed: give targeted feedback and ask for a corrected version.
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

    # Nothing passed the example test; return the best we have.
    return best_code or (extract_code(reply) if 'reply' in dir() else "")
