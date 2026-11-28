"""Harness: generate a solution, self-verify against the example tests, and
iterate with error feedback plus a robustness critique pass until the example
tests pass (or the call budget runs out).

Phase 1: generate a solution that passes the example test (with retry feedback).
Phase 2: ask the model to act as a grader and write hidden edge-case tests, then
ask it to harden the solution against both the examples and those hidden tests.
The hardened code is only accepted if it still passes the example test AND the
LLM-generated hidden tests; otherwise we conservatively fall back to the
example-passing solution. This never makes the result worse.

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
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S)
    return blocks[0] if blocks else text


def extract_asserts(text: str) -> list[str]:
    """Pull single-line `assert ...` statements out of free-form model text."""
    out = []
    for line in text.splitlines():
        m = re.search(r"assert\s+.+", line)
        if m:
            out.append(m.group(0).strip())
    return out


def _run(path: str, timeout: int = TIMEOUT_S):
    p = subprocess.run(
        [sys.executable, "-I", "-S", "-B", path],
        capture_output=True, text=True, timeout=timeout,
    )
    detail = (p.stderr or p.stdout)[-800:]
    return p.returncode == 0, detail


def run_tests(code: str, tests: list[str], timeout: int = TIMEOUT_S) -> tuple[bool, str]:
    """Execute the solution together with a list of test lines; return (ok, detail)."""
    if not tests:
        return True, ""
    test_src = "\n".join(tests)
    with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False) as f:
        f.write(code + "\n\n" + test_src)
        path = f.name
    try:
        return _run(path, timeout)
    except subprocess.TimeoutExpired:
        return False, "timeout"
    finally:
        os.unlink(path)


def solve(problem: dict, llm) -> str:
    examples = problem.get("example_tests", [])
    entry = problem["entry_point"]
    user = (
        PROMPT.replace("{{PROMPT}}", problem["prompt"])
        .replace("{{ENTRY_POINT}}", entry)
        .replace("{{EXAMPLES}}", "\n".join(examples))
    )

    if not examples:
        reply = llm([{"role": "user", "content": user}], temperature=0.2)
        return extract_code(reply)

    calls = 0

    def call(messages, temperature=0.2):
        nonlocal calls
        calls += 1
        return llm(messages, temperature=temperature)

    # ---- Phase 1: obtain an example-passing solution -----------------------
    messages = [{"role": "user", "content": user}]
    best_ex = None        # example-passing code
    best_ex_reply = None  # the raw reply that produced it
    last_fail = None      # fallback if no solution passes the example

    while calls < MAX_CALLS and best_ex is None:
        reply = call(messages)
        code = extract_code(reply)
        if not code.strip():
            continue
        ok, detail = run_tests(code, examples)
        if ok:
            best_ex, best_ex_reply = code, reply
            break
        if last_fail is None:
            last_fail = code
        feedback = (
            "Your previous solution did not pass the example test. "
            "Here is the error output:\n\n"
            f"{detail}\n\n"
            "Carefully re-read the task and the example test. Explain the bug "
            "in one short sentence, then provide the FULL corrected solution "
            "in a single ```python code block. Do not change the function name "
            f"`{entry}`."
        )
        messages = [
            {"role": "user", "content": user},
            {"role": "assistant", "content": reply},
            {"role": "user", "content": feedback},
        ]

    if best_ex is None:
        return last_fail or ""

    # ---- Phase 2: hardening against hidden edge cases ----------------------
    # Reserve at least 2 calls for (a) writing hidden tests and (b) hardening.
    if calls > MAX_CALLS - 2:
        return best_ex

    # (a) Model acts as grader: produce hidden edge-case assertions.
    test_prompt = (
        "You are now acting as the grader for the task above. The candidate "
        "solution passes the example test, but a robust grader would also test "
        "edge cases the example does not reveal. Write 4-8 additional hidden "
        "test assertions (raw Python `assert` statements, one per line) that "
        "would catch bugs in a naive implementation. Cover: empty inputs, "
        "negative numbers, zeros, duplicates, single-element inputs, boundary "
        "values, whitespace, exact return type (tuple vs list vs string), and "
        "element ordering. The assertions must call the function "
        f"`{entry}` and be self-contained (no helper functions). "
        "Reply with ONLY the assert lines, no code block markers, no explanation."
    )
    tests_reply = call(
        [{"role": "user", "content": user},
         {"role": "assistant", "content": best_ex_reply},
         {"role": "user", "content": test_prompt}],
        temperature=0.2,
    )
    hidden = extract_asserts(tests_reply)

    # (b) Harden the solution against examples + hidden tests.
    if hidden:
        crit = (
            "Your solution passes the example test. A grader will additionally "
            "test these hidden cases:\n\n"
            + "\n".join(hidden)
            + "\n\n"
            "Review the task and every hidden case. If your current solution "
            "already handles all of them correctly, reply 'UNCHANGED' followed "
            "by the exact same code. Otherwise provide the hardened FULL "
            "solution in a single ```python code block. Do not change the "
            f"function name `{entry}`."
        )
        crit_reply = call(
            [{"role": "user", "content": user},
             {"role": "assistant", "content": best_ex_reply},
             {"role": "user", "content": crit}],
            temperature=0.2,
        )
        crit_code = extract_code(crit_reply)
        if crit_code.strip() and "UNCHANGED" not in crit_reply:
            # Accept only if it still passes the example AND the hidden tests.
            eok, _ = run_tests(crit_code, examples)
            if eok:
                hok, hdetail = run_tests(crit_code, hidden)
                if hok:
                    return crit_code
                # Hidden tests may be unreliable; fall back to best_ex below.

    return best_ex
