"""Harness: generate, verify against example tests, add self-generated edge-case
tests, and iteratively repair against actual failures.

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


def extract_code(text: str) -> str:
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S)
    return blocks[0] if blocks else text


def extract_assertions(text: str) -> str:
    """Pull out a block of assert statements from a reply."""
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S)
    body = blocks[0] if blocks else text
    lines = [ln for ln in body.splitlines() if ln.strip().startswith("assert")]
    return "\n".join(lines)


def run_code(code: str, tests: str) -> tuple[bool, str]:
    with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False) as f:
        f.write(code + "\n\n" + tests)
        path = f.name
    try:
        p = subprocess.run(
            [sys.executable, "-I", "-S", "-B", path],
            capture_output=True, text=True, timeout=8,
        )
        detail = (p.stderr or p.stdout)
        return p.returncode == 0, detail[-1500:]
    except subprocess.TimeoutExpired:
        return False, "timeout"
    finally:
        os.unlink(path)


def build_user(problem, extra=""):
    return (
        PROMPT.replace("{{PROMPT}}", problem["prompt"])
        .replace("{{ENTRY_POINT}}", problem["entry_point"])
        .replace("{{EXAMPLES}}", "\n".join(problem["example_tests"]))
        + extra
    )


def solve(problem: dict, llm) -> str:
    examples = "\n".join(problem["example_tests"])
    entry = problem["entry_point"]
    user = build_user(problem)
    calls = 0

    # --- Phase 1: initial generation + example-test repair ---
    reply = llm([{"role": "user", "content": user}])
    calls += 1
    code = extract_code(reply)
    ok, detail = run_code(code, examples)
    while not ok and calls < MAX_CALLS - 2:
        repair = (
            "\n\nYour previous attempt produced the following error when run against "
            "the example tests:\n```\n%s\n```\n"
            "Fix the function so it passes ALL example tests. Return the complete "
            "corrected solution in a single ```python code block." % detail
        )
        reply = llm([{"role": "user", "content": user},
                     {"role": "assistant", "content": code},
                     {"role": "user", "content": repair}])
        calls += 1
        code = extract_code(reply)
        ok, detail = run_code(code, examples)

    if not ok:
        return code

    # --- Phase 2: edge-case self-tests + persistent repair ---
    edge_req = (
        "\n\nThink hard about edge cases for `%s`: empty inputs, single elements, "
        "negative numbers, zeros, duplicates, and the exact type/order of the "
        "returned value. IMPORTANT: for problems that pick a pair (e.g. a pair with "
        "maximum product), remember that two negative numbers can multiply to a "
        "large positive value, so the best pair may come from the two most negative "
        "numbers rather than the two largest. Write 4-6 additional `assert` "
        "statements that test these edge cases for `%s`, including at least one "
        "involving negative numbers and one involving zero. Put them in a ```python "
        "code block." % (entry, entry)
    )
    edge_reply = llm([{"role": "user", "content": user},
                      {"role": "assistant", "content": code},
                      {"role": "user", "content": edge_req}])
    calls += 1
    edge_tests = extract_assertions(edge_reply)

    combined = examples
    if edge_tests.strip():
        combined = examples + "\n" + edge_tests

    # Keep the best code that passes at least the example tests.
    best = code
    eok, edetail = run_code(code, combined)
    if eok:
        return code

    # Repair against the edge-case failures, feeding actual errors back.
    code2 = code
    while calls < MAX_CALLS:
        repair = (
            "\n\nYour function fails these additional edge-case tests:\n```\n%s\n```\n"
            "Fix it so it passes BOTH the original example tests and these edge "
            "cases. Return the complete corrected solution in a single ```python "
            "code block." % edetail
        )
        reply = llm([{"role": "user", "content": user},
                     {"role": "assistant", "content": code2},
                     {"role": "user", "content": repair}])
        calls += 1
        code2 = extract_code(reply)
        ex_ok, _ = run_code(code2, examples)
        if ex_ok:
            best = code2  # at least keep a version that passes the examples
        eok, edetail = run_code(code2, combined)
        if eok:
            return code2

    return best
