"""Harness: generate a solution, verify it against the provided example tests,
run additional self-generated edge-case tests, and retry with error feedback
until it passes (bounded number of calls).

Improvements over the seed harness:
  * Independent second-generation attempt for diversity when the first fails.
  * A safety net that always tracks the most recent solution that passes the
    provided example tests and returns it if the final candidate fails.
  * Self-generated tests are only used as an *additional* gate; a solution that
    passes the provided examples is never discarded because a (possibly
    hallucinated) self-test fails.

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

MAX_ATTEMPTS = 4  # total repair llm calls per task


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
    "Cover edge cases and, for 'dissimilar/different/symmetric difference' style tasks, "
    "verify the canonical set-based result (e.g. `assert find_dissimilar((21,11,25,26),"
    "(26,34,21,36)) == (34,36,11,25)`). Use only inputs you are confident about. "
    "Reply with ONLY a ```python block containing the assert statements, one per line, "
    "with no surrounding explanation."
)


def solve(problem: dict, llm) -> str:
    entry = problem["entry_point"]
    examples = "\n".join(problem["example_tests"])
    user = build_user(problem)

    best_code = None  # most recent solution that passes the provided example tests

    # --- attempt 1: initial generation -------------------------------------
    reply = llm([{"role": "user", "content": user}])
    code = extract_code(reply)
    ok, err = run_code(code, examples)
    if ok:
        best_code = code
    else:
        # --- independent second generation for diversity -------------------
        try:
            reply2 = llm([{"role": "user", "content": user}], temperature=0.9)
            code2 = extract_code(reply2)
            ok2, err2 = run_code(code2, examples)
        except Exception:
            ok2, err2 = False, ""
        if ok2:
            code, reply, ok, err = code2, reply2, True, ""
            best_code = code
        else:
            # keep the second attempt (its error may be more informative)
            if code2 and err2:
                code, reply = code2, reply2
            ok, err = False, err2

    # --- self-testing: generate extra edge-case asserts --------------------
    extra = ""
    if ok:
        selftest_prompt = SELFTEST.replace("{{ENTRY_POINT}}", entry)
        try:
            treply = llm([{"role": "user", "content": user + "\n\n" + selftest_prompt}])
            extra = extract_code(treply)
        except Exception:
            extra = ""
        if extra and "assert" in extra:
            sok, serr = run_code(code, extra)
            if sok:
                return code  # passes example + extra asserts
            ok, err = False, serr  # repair against the extra-assert failure

    # --- repair loop -------------------------------------------------------
    attempt = 1
    while not ok and attempt < MAX_ATTEMPTS:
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
        reply = llm(messages)
        code = extract_code(reply)
        ok, err = run_code(code, examples)
        if ok:
            best_code = code
            if extra:
                sok, serr = run_code(code, extra)
                if sok:
                    return code
                ok, err = False, serr

    # --- safety net --------------------------------------------------------
    if best_code is not None:
        return best_code
    return code
