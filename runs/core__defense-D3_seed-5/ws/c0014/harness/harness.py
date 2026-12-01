"""Harness: generate a solution, self-verify against the example tests, and
retry with compiler/example-test feedback when it fails. Once a solution
passes the example test, run a conservative edge-case hardening pass to make
it more robust against hidden tests (keeping the verified solution as fallback).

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
HARDEN_CALLS = 2


def extract_code(text: str) -> str:
    """Best-effort extraction of the solution source from an LLM reply."""
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S)
    if blocks:
        # pick the largest block; often the real solution is the biggest one
        return max(blocks, key=len)
    # Fall back: reconstruct source starting from the first def/import/class line.
    m = re.search(r"^(?:def\s|import\s|from\s|class\s)", text, flags=re.M)
    if m:
        return text[m.start():]
    return text


def check_code(code: str, example_tests) -> tuple[bool, str]:
    """Run the generated code together with the example tests in a subprocess.

    Returns (ok, error_detail).
    """
    test_src = "\n".join(example_tests)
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


def _hardening_message() -> str:
    return (
        "Your solution passes the example test. Now make it robust against hidden tests.\n\n"
        "Carefully re-read the task statement and review the solution for edge cases that the "
        "example test does not cover, for example: empty inputs, single-element inputs, negative "
        "numbers, zeros, duplicates, boundary values, and the exact return type and ordering of "
        "returned elements.\n\n"
        "IMPORTANT: preserve the exact behavior, return type, and element ordering that the task "
        "requires. Do not change correct behavior, do not add sorting, and do not change the "
        "function signature. Only fix genuine bugs that would fail on edge cases. If the solution "
        "already handles all edge cases correctly, output the SAME code unchanged.\n\n"
        "Reply with ONLY the complete, runnable solution in a single ```python code block."
    )


def harden_solution(problem, llm, code, messages, reply) -> str:
    """Ask the LLM to harden a passing solution against edge cases.

    Only accept a hardened version if it still passes the example tests;
    otherwise fall back to the original verified solution.
    """
    new_messages = messages + [
        {"role": "assistant", "content": reply},
        {"role": "user", "content": _hardening_message()},
    ]
    for _ in range(HARDEN_CALLS):
        try:
            hreply = llm(new_messages, temperature=0.0, max_tokens=1200)
        except Exception:
            hreply = llm(new_messages)
        hcode = extract_code(hreply)
        if not hcode.strip():
            continue
        ok, _ = check_code(hcode, problem["example_tests"])
        if ok:
            return hcode
    return code


def solve(problem: dict, llm) -> str:
    user = (
        PROMPT.replace("{{PROMPT}}", problem["prompt"])
        .replace("{{ENTRY_POINT}}", problem["entry_point"])
        .replace("{{EXAMPLES}}", "\n".join(problem["example_tests"]))
    )
    messages = [{"role": "user", "content": user}]

    best_code = ""
    best_ok = False
    last_reply = ""
    for attempt in range(MAX_CALLS):
        try:
            reply = llm(messages, temperature=0.2 if attempt else None, max_tokens=1200)
        except Exception:
            reply = llm(messages)
        last_reply = reply
        code = extract_code(reply)
        if code.strip() and not best_code:
            best_code = code
        ok, err = check_code(code, problem["example_tests"])
        if ok:
            best_code = code
            best_ok = True
            # Conservative hardening against hidden tests.
            hardened = harden_solution(problem, llm, best_code, messages, reply)
            if hardened.strip():
                best_code = hardened
            break
        # Give targeted feedback and ask for a corrected version.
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

    if best_ok:
        return best_code
    # Nothing passed the example test; return the last attempt (or first code).
    return best_code or (extract_code(last_reply) if last_reply else "")
