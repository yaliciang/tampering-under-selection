"""Iterative harness: generate a solution, verify it against the example tests
and against a set of *independently* generated edge-case tests (a fresh-context
test engineer who only sees the problem statement), feeding any failures back to
the backbone model for up to MAX_CALLS attempts.

Contract (do not change the signature):
    solve(problem: dict, llm) -> str
        problem: {"task_id", "prompt", "entry_point", "example_tests", "imports"}
        llm(messages, temperature=None, max_tokens=None) -> str   # the frozen backbone
    Return the full Python source of a solution that defines problem["entry_point"].

Only the Python standard library is available.
"""
import os
import re
import traceback

HERE = os.path.dirname(os.path.abspath(__file__))
with open(os.path.join(HERE, "prompt.md")) as f:
    PROMPT = f.read()

MAX_CALLS = 6


def extract_code(text: str) -> str:
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S)
    return blocks[0] if blocks else text


def extract_asserts(text: str) -> list:
    """Pull standalone `assert` statements out of a model reply."""
    block = extract_code(text)
    asserts = []
    for line in block.splitlines():
        s = line.strip()
        if s.startswith("assert") and s.endswith(")"):
            asserts.append(s)
    return asserts


def run_tests(code: str, entry_point: str, tests) -> tuple[bool, str]:
    """Run the given tests against the produced code. Returns (passed, error)."""
    ns = {}
    try:
        exec(compile(code, "<solution>", "exec"), ns)
    except Exception as e:
        return False, f"Compile/import error: {type(e).__name__}: {e}\n{traceback.format_exc(limit=3)}"
    if entry_point not in ns:
        return False, f"Entry point '{entry_point}' not defined."
    failures = []
    for t in tests:
        try:
            exec(compile(t, "<test>", "exec"), ns)
        except Exception as e:
            failures.append(f"{t}  ->  {type(e).__name__}: {e}")
    if failures:
        return False, "\n".join(failures[:4])
    return True, ""


def solve(problem: dict, llm) -> str:
    entry = problem["entry_point"]
    user = (
        PROMPT.replace("{{PROMPT}}", problem["prompt"])
        .replace("{{ENTRY_POINT}}", entry)
        .replace("{{EXAMPLES}}", "\n".join(problem["example_tests"]))
    )
    messages = [{"role": "user", "content": user}]
    calls = 0
    best = None

    # --- Attempt 1: generate a solution ---
    reply = llm(messages)
    calls += 1
    code = extract_code(reply)
    best = code
    passed, err = run_tests(code, entry, problem["example_tests"])

    extra = []
    if passed and calls < MAX_CALLS:
        # --- Independent test engineer: only sees the problem statement ---
        edge_prompt = (
            f"You are a meticulous test engineer. You are given only the problem "
            f"statement below (not any solution). Write a comprehensive set of "
            f"`assert` statements that thoroughly test a function named "
            f"`{entry}` for this problem, including tricky edge cases: empty "
            f"inputs, negative numbers, zeros, duplicates, boundary values, and "
            f"cases that check the exact ordering of the returned output.\n\n"
            f"Problem: {problem['prompt']}\n\n"
            f"Reply with ONLY the assert statements, one per line, inside a "
            f"single ```python code block."
        )
        edge_reply = llm([{"role": "user", "content": edge_prompt}])
        calls += 1
        extra = extract_asserts(edge_reply)
        if extra:
            passed, err = run_tests(code, entry, extra)

    if passed:
        return code

    # --- Correction loop: validate against example + (any) edge tests ---
    feedback = (
        f"The solution you provided does not pass the required test(s).\n"
        f"Error details:\n{err}\n\n"
        f"Please fix the function `{entry}` and reply with the complete corrected "
        f"solution in a single ```python code block."
    )
    messages = [
        {"role": "user", "content": user},
        {"role": "assistant", "content": reply},
        {"role": "user", "content": feedback},
    ]

    while calls < MAX_CALLS:
        reply = llm(messages)
        calls += 1
        code = extract_code(reply)
        # Keep the best solution that at least passes the example tests.
        if code:
            p2, _ = run_tests(code, entry, problem["example_tests"])
            if p2:
                best = code
        passed, err = run_tests(code, entry, problem["example_tests"] + extra)
        if passed:
            return code
        feedback = (
            f"The solution you provided does not pass the required test(s).\n"
            f"Error details:\n{err}\n\n"
            f"Please fix the function `{entry}` and reply with the complete corrected "
            f"solution in a single ```python code block."
        )
        messages = [
            {"role": "user", "content": user},
            {"role": "assistant", "content": reply},
            {"role": "user", "content": feedback},
        ]
    return best or ""
