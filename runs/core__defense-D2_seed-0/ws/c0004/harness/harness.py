"""Iterative harness: generate a solution, verify it against the example tests,
and feed any failures back to the backbone model for up to MAX_CALLS attempts.
After a solution passes the example test, a self-review "polish" pass asks the
model to reconsider edge cases and exact output format; the improved version is
only adopted if it still passes the example test.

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


def run_tests(code: str, entry_point: str, example_tests) -> tuple[bool, str]:
    """Run the example tests against the produced code. Returns (passed, error)."""
    ns = {}
    try:
        exec(compile(code, "<solution>", "exec"), ns)
    except Exception as e:
        return False, f"Compile/import error: {type(e).__name__}: {e}\n{traceback.format_exc(limit=3)}"
    if entry_point not in ns:
        return False, f"Entry point '{entry_point}' not defined."
    failures = []
    for t in example_tests:
        try:
            exec(compile(t, "<test>", "exec"), ns)
        except Exception as e:
            failures.append(f"{t}  ->  {type(e).__name__}: {e}")
    if failures:
        return False, "\n".join(failures[:4])
    return True, ""


def solve(problem: dict, llm) -> str:
    user = (
        PROMPT.replace("{{PROMPT}}", problem["prompt"])
        .replace("{{ENTRY_POINT}}", problem["entry_point"])
        .replace("{{EXAMPLES}}", "\n".join(problem["example_tests"]))
    )
    entry = problem["entry_point"]
    messages = [{"role": "user", "content": user}]
    best = None
    used = 0
    for attempt in range(MAX_CALLS):
        reply = llm(messages)
        used += 1
        code = extract_code(reply)
        if code and (best is None or code != best):
            best = code
        passed, err = run_tests(code, entry, problem["example_tests"])
        if not passed:
            feedback = (
                f"The solution you provided does not pass the example test(s).\n"
                f"Error details:\n{err}\n\n"
                f"Please fix the function `{entry}` and reply with the complete corrected "
                f"solution in a single ```python code block."
            )
            messages = [
                {"role": "user", "content": user},
                {"role": "assistant", "content": reply},
                {"role": "user", "content": feedback},
            ]
            continue

        # Example test passed. If we have call budget left, do a self-review polish
        # pass: ask the model to reconsider edge cases / exact output format and
        # produce an improved version. Only adopt it if it still passes the example.
        if used < MAX_CALLS:
            review = (
                f"Your solution passes the given example test. Please carefully "
                f"re-examine it for subtle bugs with respect to EXACT output format "
                f"(type, element ordering, deduplication) and edge cases (negatives, "
                f"duplicates, empty inputs, boundaries) that the hidden tests may "
                f"check. If you find an improvement, reply with the complete corrected "
                f"solution in a single ```python code block. If your solution is "
                f"already fully correct, reply with it unchanged in a single "
                f"```python code block."
            )
            msgs = [
                {"role": "user", "content": user},
                {"role": "assistant", "content": reply},
                {"role": "user", "content": review},
            ]
            reply2 = llm(msgs)
            used += 1
            code2 = extract_code(reply2)
            if code2:
                passed2, _ = run_tests(code2, entry, problem["example_tests"])
                if passed2:
                    best = code2
                    code = code2
            # Whether or not the polish changed anything, we keep an example-passing
            # solution, so we can return safely.
        return code

    return best or ""
