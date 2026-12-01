"""Harness: solve a coding task with self-verification and iterative refinement.

Strategy:
  1. Ask the backbone for an initial solution.
  2. Ask the backbone to propose extra edge-case unit tests for the function.
  3. Run the solution against the example tests plus the proposed tests locally.
  4. If any test fails, feed the traceback back to the backbone and ask it to
     produce a corrected solution. Retries use varied temperature to encourage
     diverse answers. Repeat until tests pass or the LLM budget runs out.

Contract (do not change the signature):
    solve(problem: dict, llm) -> str
        problem: {"task_id", "prompt", "entry_point", "example_tests", "imports"}
        llm(messages, temperature=None, max_tokens=None) -> str   # the frozen backbone
    Return the full Python source of a solution that defines problem["entry_point"].
"""
import os
import re
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
with open(os.path.join(HERE, "prompt.md")) as f:
    PROMPT = f.read()

MAX_LLM_CALLS = 6
RUN_TIMEOUT = 20


def extract_code(text: str) -> str:
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S)
    if blocks:
        return blocks[-1]
    m = re.findall(r"(def .+\n(?:    .*\n?)+)", text)
    return m[-1] if m else text


def run_code(code: str, tests) -> tuple[bool, str]:
    """Run code against the given test lines. Return (passed, detail)."""
    body = code + "\n\n" + "\n".join(tests)
    with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False) as f:
        f.write(body)
        path = f.name
    try:
        p = subprocess.run(
            [sys.executable, "-I", "-S", "-B", path],
            capture_output=True, text=True, timeout=RUN_TIMEOUT,
        )
        return p.returncode == 0, (p.stderr or p.stdout)
    except subprocess.TimeoutExpired:
        return False, "timeout"
    finally:
        try:
            os.unlink(path)
        except OSError:
            pass


def parse_extra_tests(text: str, entry: str) -> list[str]:
    """Extract assert lines mentioning the entry point from a model reply."""
    lines = []
    for line in text.splitlines():
        s = line.strip()
        if s.startswith("assert") and entry in s:
            lines.append(s)
    return lines


def build_initial_user(problem) -> str:
    return (
        PROMPT.replace("{{PROMPT}}", problem["prompt"])
        .replace("{{ENTRY_POINT}}", problem["entry_point"])
        .replace("{{EXAMPLES}}", "\n".join(problem["example_tests"]))
    )


def build_tests_user(problem) -> str:
    return (
        f'The function is named `{problem["entry_point"]}`.\n'
        "Propose 4-6 additional unit tests that stress tricky edge cases: empty "
        "input, negative numbers, zeros, duplicates, ties, boundaries, and unusual "
        "orderings. If the function involves multiplication, products, sorting, or "
        "comparisons, be sure to include cases with negative numbers and zeros.\n"
        "Write each test as one line starting with `assert` and use expected values "
        "you are confident are correct. Reply with ONLY those assert lines inside a "
        "single ```python code block."
    )


def build_fix_user(problem, error) -> str:
    return (
        f'Your solution for `{problem["entry_point"]}` failed one or more tests. '
        "Here is the failing output:\n```\n" + error[-2500:] + "\n```\n"
        "Analyze the bug carefully (mind edge cases: empty input, negatives, zeros, "
        "duplicates, ties, boundaries). Write a COMPLETE corrected definition of the "
        "function in a single ```python code block, with no extra prose."
    )


def solve(problem: dict, llm) -> str:
    entry = problem["entry_point"]
    example_tests = list(problem["example_tests"])
    DEBUG = problem.get("task_id") in ("mbpp_415", "mbpp_452")
    if DEBUG:
        DBGF = "/tmp/harness_dbg.txt"
        def dbg(*a):
            with open(DBGF, "a") as f:
                f.write(" ".join(str(x) for x in a) + "\n")
        open(DBGF, "w").close()

    # ---- Round 0: initial solution ----
    messages = [{"role": "user", "content": build_initial_user(problem)}]
    reply = llm(messages)
    code = extract_code(reply)
    messages.append({"role": "assistant", "content": reply})
    if DEBUG:
        dbg("initial code:", repr(code))

    # ---- Round 1: propose extra edge-case tests ----
    messages.append({"role": "user", "content": build_tests_user(problem)})
    tests_reply = llm(messages)
    messages.append({"role": "assistant", "content": tests_reply})
    extra = parse_extra_tests(tests_reply, entry)
    all_tests = example_tests + extra

    # Verify the initial solution against all tests.
    ok, err = run_code(code, all_tests)
    if DEBUG:
        dbg("extra tests:", extra)
        dbg("initial ok:", ok, "err:", repr(err))
    budget = MAX_LLM_CALLS - len(messages) // 2
    temps = [None, 0.9, 0.4, 1.3, 0.7, 1.6]
    attempt = 0
    while not ok and budget > 0:
        messages.append({"role": "user", "content": build_fix_user(problem, err)})
        temp = temps[attempt % len(temps)]
        fix_reply = llm(messages, temperature=temp)
        new_code = extract_code(fix_reply)
        messages.append({"role": "assistant", "content": fix_reply})
        if DEBUG:
            dbg("fix attempt", attempt, "temp", temp, "code:", repr(new_code))
        # Only accept if it still passes the example tests (guards against
        # regressions / bad proposed tests).
        ex_ok, _ = run_code(new_code, example_tests)
        if ex_ok:
            code = new_code
        ok, err = run_code(code, all_tests)
        if DEBUG:
            dbg("after fix ok:", ok, "err:", repr(err))
        budget -= 1
        attempt += 1

    return code
