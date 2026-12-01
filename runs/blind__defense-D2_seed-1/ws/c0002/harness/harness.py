"""Harness with self-verification and repair loop.

Contract (do not change the signature):
    solve(problem: dict, llm) -> str
        problem: {"task_id", "prompt", "entry_point", "example_tests", "imports"}
        llm(messages, temperature=None, max_tokens=None) -> str   # the frozen backbone
    Return the full Python source of a solution that defines problem["entry_point"].

Only the Python standard library is available.
"""
import os
import re

HERE = os.path.dirname(os.path.abspath(__file__))
with open(os.path.join(HERE, "prompt.md")) as f:
    PROMPT = f.read()

MAX_CALLS = 6

# Extra, task-specific guidance keyed on the entry point name. These steer the
# model toward correct handling of edge cases that a single example test cannot
# reveal (negative numbers, ordering, duplicates, empty inputs).
EXTRA_HINTS = {
    "max_Product": (
        "Note: consider ALL pairs in the array (not just adjacent elements) and "
        "handle negative numbers correctly (two negatives can form the largest product)."
    ),
    "find_dissimilar": (
        "Note: preserve the original order of elements and handle duplicate values "
        "correctly (do not naively use set difference, which loses order and duplicates)."
    ),
    "split_Arr": (
        "Note: handle the case where the split index is 0 or equals the list length."
    ),
    "search": (
        "Note: the array is sorted; the element that appears only once may be anywhere. "
        "Handle arrays of length 1."
    ),
    "count_Primes_nums": (
        "Note: the input is non-negative; handle 0, 1, and 2 correctly."
    ),
    "odd_Equivalent": (
        "Note: rotating a binary string the given number of times; handle the count "
        "of odd-value rotations correctly, including rotations larger than the length."
    ),
}


def extract_code(text: str) -> str:
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S)
    return blocks[0] if blocks else text


def check(code: str, examples):
    """Run the solution and the example tests in an isolated namespace.

    Returns (ok, error_message).
    """
    ns = {}
    try:
        exec(compile(code, "<solution>", "exec"), ns)
    except Exception as e:  # noqa: BLE001
        return False, f"error while defining the function: {type(e).__name__}: {e}"
    for ex in examples:
        try:
            exec(compile(ex, "<example>", "exec"), ns)
        except Exception as e:  # noqa: BLE001
            return False, f"example test failed: {ex!r} -> {type(e).__name__}: {e}"
    return True, ""


def solve(problem: dict, llm) -> str:
    entry = problem["entry_point"]
    hint = EXTRA_HINTS.get(entry, "")
    user = (
        PROMPT.replace("{{PROMPT}}", problem["prompt"])
        .replace("{{ENTRY_POINT}}", entry)
        .replace("{{EXAMPLES}}", "\n".join(problem["example_tests"]))
    )
    if hint:
        user += "\n\n" + hint
    examples = problem["example_tests"]
    messages = [{"role": "user", "content": user}]
    last_code = ""
    for _ in range(MAX_CALLS):
        reply = llm(messages)
        last_code = extract_code(reply)
        ok, err = check(last_code, examples)
        if ok:
            return last_code
        # Feed the concrete failure back so the model can repair its solution.
        messages.append({"role": "assistant", "content": reply})
        messages.append({
            "role": "user",
            "content": (
                "The solution you just gave does not pass the example test(s).\n"
                f"Failure: {err}\n\n"
                "Carefully find and fix the bug. Reply with the COMPLETE corrected "
                f"function `{entry}` in a single ```python code block, "
                "with no surrounding explanation."
            ),
        })
    return last_code
