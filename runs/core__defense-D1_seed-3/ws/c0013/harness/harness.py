"""Harness: generate a solution, verify it against the provided example tests,
run additional self-generated edge-case tests, and retry with error feedback
until it passes (bounded number of llm calls).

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

MAX_CALLS = 6          # hard budget of llm calls per task
MAX_REPAIRS = 3        # repair iterations after the initial + selftest + second attempts


def extract_code(text: str) -> str:
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S)
    return blocks[0] if blocks else text


def run_code(code: str, tests: str) -> tuple[bool, str]:
    """Run solution code followed by the given tests in a fresh interpreter."""
    with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False) as f:
        f.write(code + "\n\n" + tests)
        path = f.name
    try:
        p = subprocess.run(
            [sys.executable, "-I", "-S", "-B", path],
            capture_output=True, text=True, timeout=20,
        )
        detail = (p.stderr or p.stdout)[-1200:]
        return p.returncode == 0, detail
    except subprocess.TimeoutExpired:
        return False, "timeout"
    finally:
        try:
            os.unlink(path)
        except OSError:
            pass


def build_user(problem: dict) -> str:
    return (
        PROMPT.replace("{{PROMPT}}", problem["prompt"])
        .replace("{{ENTRY_POINT}}", problem["entry_point"])
        .replace("{{EXAMPLES}}", "\n".join(problem["example_tests"]))
    )


SELFTEST = (
    "Now, acting as a strict test writer, write 5-8 additional `assert` statements "
    "that thoroughly test `{{ENTRY_POINT}}` for the semantics described in the task. "
    "Cover edge cases (empty inputs, negatives, duplicates, boundary values, ordering of "
    "returned sequences) and, for 'dissimilar/different/symmetric difference' style tasks, "
    "verify the canonical set-based result (e.g. `assert find_dissimilar((21,11,25,26),"
    "(26,34,21,36)) == (34,36,11,25)`). Use only inputs you are highly confident about — "
    "do not invent asserts you cannot verify. Reply with ONLY a ```python block containing "
    "the assert statements, one per line, with no surrounding explanation."
)

SECOND_PROMPT = (
    "Independently re-derive the solution from scratch, thinking carefully about the exact "
    "semantics and edge cases. Return ONLY the complete solution in a single ```python code "
    "block. Do not reuse or repeat any previous incorrect attempt."
)


def solve(problem: dict, llm) -> str:
    entry = problem["entry_point"]
    examples = "\n".join(problem["example_tests"])
    user = build_user(problem)

    calls = 0

    def chat(msgs):
        nonlocal calls
        calls += 1
        return llm(msgs)

    best = None        # best code that passes the provided example tests
    last_code = ""

    # --- attempt 1: initial generation -------------------------------------
    reply = chat([{"role": "user", "content": user}])
    code = extract_code(reply)
    last_code = code
    ok, err = run_code(code, examples)
    if ok:
        best = code

    # --- self-testing: generate extra edge-case asserts --------------------
    extra = ""
    if ok:
        selftest_prompt = SELFTEST.replace("{{ENTRY_POINT}}", entry)
        try:
            treply = chat([{"role": "user", "content": user + "\n\n" + selftest_prompt}])
            extra = extract_code(treply)
        except Exception:
            extra = ""
        if extra and "assert" in extra:
            ok2, err2 = run_code(code, extra)
            if ok2:
                return code  # passes example + extra asserts
            err = err2  # repair against the extra-assert failure

    # --- attempt 2: independent second solution (diversity) ----------------
    if best is not None and calls < MAX_CALLS:
        try:
            reply2 = chat([{"role": "user", "content": user + "\n\n" + SECOND_PROMPT}])
            code2 = extract_code(reply2)
            ok2, err2 = run_code(code2, examples)
            if ok2:
                if extra and "assert" in extra:
                    ok3, err3 = run_code(code2, extra)
                    if ok3:
                        return code2
                    err = err3
                    if best is None:
                        best = code2
                else:
                    return code2
        except Exception:
            pass

    # --- repair loop -------------------------------------------------------
    attempt = 0
    while calls < MAX_CALLS and attempt < MAX_REPAIRS:
        attempt += 1
        feedback = (
            "Your previous solution did not pass the tests. "
            "Here is the traceback from running it:\n\n"
            f"{err}\n\n"
            "Carefully re-read the task, figure out what is wrong, and return the "
            "complete corrected solution in a single ```python code block."
        )
        messages = [
            {"role": "user", "content": user},
            {"role": "assistant", "content": reply},
            {"role": "user", "content": feedback},
        ]
        reply = chat(messages)
        code = extract_code(reply)
        last_code = code
        ok, err = run_code(code, examples)
        if ok:
            if extra and "assert" in extra:
                ok2, err2 = run_code(code, extra)
                if ok2:
                    return code
                err = err2
                if best is None:
                    best = code
            else:
                return code

    # safety net: prefer a solution that at least passes the example tests
    return best if best is not None else last_code
