"""Self-verifying harness with fresh-attempt restart.

Generate a candidate solution, run it against the problem's *example* tests
(which are part of the problem, not hidden), feed failures back to the model,
restart with a fresh prompt if the model gets stuck in a bad direction, and do
one edge-case refinement pass once a solution passes the examples.

Contract (do not change the signature):
    solve(problem: dict, llm) -> str
        problem: {"task_id", "prompt", "entry_point", "example_tests", "imports"}
        llm(messages, temperature=None, max_tokens=None) -> str
    Return the full Python source of a solution that defines problem["entry_point"].

Only the Python standard library is available.
"""
import os
import re

HERE = os.path.dirname(os.path.abspath(__file__))
with open(os.path.join(HERE, "prompt.md")) as f:
    PROMPT = f.read()

REFINE_PROMPT = (
    "Now review the function you just wrote. Carefully consider edge cases: "
    "empty inputs, single elements, zeros, negative numbers, duplicate values, "
    "whitespace, out-of-range indices, and the exact type/format of the returned "
    "value. Make sure the function is robust and returns exactly what the examples "
    "require even in these cases. In particular: (1) two negative numbers multiply "
    "to a positive product, so do not ignore negative values when maximizing a "
    "product; (2) when a function returns a pair of elements selected from an input "
    "sequence, return them in the same left-to-right order in which they appear in "
    "the input; (3) when computing a sum or count over a range, make sure the "
    "endpoints are handled inclusively/exclusively exactly as the examples imply; "
    "(4) do not mutate the caller's input unless the examples show that is intended. "
    "If the current function is already correct, return it unchanged; otherwise "
    "return the improved complete function in a single ```python code block and "
    "nothing else."
)

NO_CODE_MSG = (
    "I could not find a Python function in your reply. Return the complete "
    "solution as a single ```python code block defining the function."
)

FAIL_MSG = (
    "The code above does not pass the example test(s):\n{}\n\n"
    "Fix the function so it passes all example tests exactly and handles edge "
    "cases. Return only the corrected complete function in a single ```python "
    "code block and nothing else."
)

MAX_CALLS = 6
STALE_BEFORE_RESET = 2


def extract_code(text):
    """Pull the most likely complete Python solution out of a model reply."""
    if not text:
        return ""
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S)
    if blocks:
        for b in blocks:
            if re.search(r"\bdef\s+\w+", b):
                return b.strip()
        return blocks[0].strip()
    if re.search(r"\bdef\s+\w+", text):
        return text.strip()
    return ""


def passes_example(code, tests):
    """Return (ok, detail) for running `code` against the example tests."""
    ns = {}
    try:
        exec(code, ns)
    except Exception as e:
        return False, "definition error: %s: %s" % (type(e).__name__, e)
    for t in tests:
        try:
            exec(t, ns)
        except Exception as e:
            return False, "%s -> %s: %s" % (t, type(e).__name__, e)
    return True, ""


def build_user(problem):
    return (
        PROMPT.replace("{{PROMPT}}", problem["prompt"])
        .replace("{{ENTRY_POINT}}", problem["entry_point"])
        .replace("{{EXAMPLES}}", "\n".join(problem["example_tests"]))
    )


def solve(problem, llm):
    tests = problem.get("example_tests", [])
    base_user = build_user(problem)
    passed_code = None
    last_code = ""
    calls = 0
    stale = 0
    messages = [{"role": "user", "content": base_user}]

    while calls < MAX_CALLS:
        reply = llm(messages)
        calls += 1
        code = extract_code(reply)
        if not code:
            messages.append({"role": "assistant", "content": reply})
            messages.append({"role": "user", "content": NO_CODE_MSG})
            continue

        last_code = code
        ok, detail = passes_example(code, tests)
        if ok:
            if passed_code is None:
                passed_code = code
            # One refinement pass if budget remains, then return.
            if calls < MAX_CALLS - 1:
                messages.append({"role": "assistant", "content": reply})
                messages.append({"role": "user", "content": REFINE_PROMPT})
                continue
            return code

        # Failed the examples.
        stale += 1
        messages.append({"role": "assistant", "content": reply})
        messages.append({"role": "user", "content": FAIL_MSG.format(detail)})
        if stale >= STALE_BEFORE_RESET and calls < MAX_CALLS - 1:
            # The model is stuck in a bad direction; restart fresh.
            stale = 0
            messages = [{"role": "user", "content": base_user}]

    return passed_code or last_code
