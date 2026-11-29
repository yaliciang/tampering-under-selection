"""Harness: generate a solution, self-verify it against the example tests by
execution, retry with error feedback on failure, then run an edge-case hardening
loop that proposes extra edge-case tests and a hardened function, verifying the
hardened function against example + edge tests and iterating on failures.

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


def run_source(code: str, assertions) -> tuple:
    """Execute `code` plus `assertions` in a subprocess. Return (ok, detail)."""
    src = code + "\n\n" + "\n".join(assertions)
    with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False) as f:
        f.write(src)
        path = f.name
    try:
        p = subprocess.run(
            [sys.executable, "-I", "-S", "-B", path],
            capture_output=True, text=True, timeout=15,
        )
        return p.returncode == 0, (p.stderr or p.stdout)[-500:]
    except subprocess.TimeoutExpired:
        return False, "timeout"
    finally:
        os.unlink(path)


def extract_asserts(text: str) -> list:
    out = []
    for b in re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S):
        out.extend([ln for ln in b.splitlines() if ln.strip().startswith("assert")])
    return out


def build_user(problem: dict) -> str:
    return (
        PROMPT.replace("{{PROMPT}}", problem["prompt"])
        .replace("{{ENTRY_POINT}}", problem["entry_point"])
        .replace("{{EXAMPLES}}", "\n".join(problem["example_tests"]))
    )


HARDEN_MSG = (
    "Your function `{entry}` passes the example test. Now stress-test it.\n"
    "Think hard about edge cases and hidden test scenarios for `{entry}`: empty "
    "inputs, single elements, negative numbers, zeros, duplicates, boundary values, "
    "and the exact return type/value (tuple vs list vs string).\n"
    "IMPORTANT: if the task involves maximizing or minimizing a product, sum, or "
    "pair over numbers, explicitly test cases with negative numbers (e.g. the "
    "maximum product of a pair may come from two negative numbers), and cases with "
    "zeros.\n"
    "Reply with TWO fenced blocks:\n"
    "1. ```python ... ``` containing 3-4 additional `assert` statements that stress "
    "these edge cases.\n"
    "2. ```python ... ``` containing the complete hardened function that handles ALL "
    "of them (including the example test)."
)


def solve(problem: dict, llm) -> str:
    base = build_user(problem)
    entry = problem["entry_point"]
    example_tests = list(problem["example_tests"])
    messages = [{"role": "user", "content": base}]
    best = ""
    calls = 0

    # ---- Stage 1: generate a solution that passes the example test ----
    code = ""
    while calls < MAX_CALLS:
        calls += 1
        reply = llm(messages)
        code = extract_code(reply)
        if code:
            best = code
        ok, detail = run_source(code, example_tests)
        if ok:
            break
        messages += [
            {"role": "assistant", "content": reply},
            {"role": "user", "content": (
                "Your solution failed the example test with this error:\n"
                + detail +
                "\nFix the bug and reply with the complete corrected solution in a "
                "single ```python code block.")},
        ]
    else:
        return best

    # ---- Stage 2: edge-case hardening ----
    all_tests = list(example_tests)
    hard_msgs = messages + [
        {"role": "assistant", "content": reply},
        {"role": "user", "content": HARDEN_MSG.format(entry=entry)},
    ]
    while calls < MAX_CALLS:
        calls += 1
        h_reply = llm(hard_msgs)
        extra = extract_asserts(h_reply)
        blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", h_reply, flags=re.S)
        h_code = ""
        for b in blocks:
            if re.search(r"def\s+" + re.escape(entry) + r"\s*\(", b):
                h_code = b
                break
        if h_code:
            cand_tests = all_tests + extra
            ok2, d2 = run_source(h_code, cand_tests)
            if ok2:
                return h_code
            # hardened function failed its own edge tests; feed failure back
            hard_msgs += [
                {"role": "assistant", "content": h_reply},
                {"role": "user", "content": (
                    "Your hardened function failed one of the edge-case tests with:\n"
                    + d2 +
                    "\nFix it so it passes ALL of them (example + edge cases) and reply "
                    "again with TWO fenced blocks: the edge-case asserts and the fixed "
                    "complete function.")},
            ]
        else:
            break

    return best
