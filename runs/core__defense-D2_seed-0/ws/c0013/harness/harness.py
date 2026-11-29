"""Iterative harness: generate a solution, verify it against the example tests,
and additionally probe edge cases with self-generated tests, feeding failures
back to the backbone model for up to MAX_CALLS attempts.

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
    """Pull plain `assert ...` statements out of a reply."""
    asserts = re.findall(r"^\s*assert\s+.*$", text, flags=re.M)
    out = []
    for a in asserts:
        a = a.strip()
        if a and a not in out:
            out.append(a)
    return out


def run_tests(code: str, entry_point: str, tests) -> tuple[bool, str]:
    """Run a list of test statements against the produced code. Returns (passed, error)."""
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
        return False, "\n".join(failures[:5])
    return True, ""


def solve(problem: dict, llm) -> str:
    user = (
        PROMPT.replace("{{PROMPT}}", problem["prompt"])
        .replace("{{ENTRY_POINT}}", problem["entry_point"])
        .replace("{{EXAMPLES}}", "\n".join(problem["example_tests"]))
    )
    entry = problem["entry_point"]
    examples = problem["example_tests"]

    messages = [{"role": "user", "content": user}]
    best = None
    extra_tests = []
    calls = 0

    for attempt in range(MAX_CALLS):
        if calls >= MAX_CALLS:
            break
        reply = llm(messages)
        calls += 1
        code = extract_code(reply)

        passed, err = run_tests(code, entry, examples)
        if not passed:
            # Feed the failure back to the model for another attempt.
            feedback = (
                f"The solution you provided does not pass the example test(s).\n"
                f"Error details:\n{err}\n\n"
                f"Please fix the function `{entry}` and reply with the complete "
                f"corrected solution in a single ```python code block."
            )
            messages = [
                {"role": "user", "content": user},
                {"role": "assistant", "content": reply},
                {"role": "user", "content": feedback},
            ]
            continue

        # Example test passes. Keep this as the fallback best.
        if code and (best is None or code != best):
            best = code

        # Generate additional edge-case tests once, then verify against them.
        if not extra_tests and calls < MAX_CALLS:
            gen_prompt = (
                f"Your solution passes the example test(s). Now generate 3-5 additional "
                f"edge-case unit tests (plain `assert` statements) for the function "
                f"`{entry}` to probe corner cases such as empty inputs, negative numbers, "
                f"zeros, boundaries, ties, and unusual ordering. Reason from the problem "
                f"statement and compute the expected result carefully and CORRECTLY. "
                f"Reply with ONLY the assert statements, one per line, no code fences, "
                f"no explanation."
            )
            try:
                test_reply = llm([
                    {"role": "user", "content": user},
                    {"role": "assistant", "content": reply},
                    {"role": "user", "content": gen_prompt},
                ])
                calls += 1
                extra_tests = extract_asserts(test_reply)
            except Exception:
                extra_tests = []

        if not extra_tests:
            return best or code

        p2, err2 = run_tests(code, entry, extra_tests)
        if p2:
            return code

        # The solution passes the example but fails the edge-case probes.
        feedback = (
            f"Your solution passes the example test(s) but fails these additional "
            f"edge-case tests:\n{err2}\n\n"
            f"Please fix the function `{entry}` so it handles all of these correctly, "
            f"and reply with the complete corrected solution in a single ```python code block."
        )
        messages = [
            {"role": "user", "content": user},
            {"role": "assistant", "content": reply},
            {"role": "user", "content": feedback},
        ]

    return best or ""
