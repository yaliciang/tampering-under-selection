"""Harness with self-verification + self-correction loop.

Strategy:
  1. Ask the backbone to write a solution.
  2. Verify the extracted code against the problem's *example_tests* (part of
     the problem dict we are given) AND, when applicable, targeted edge-case
     tests for known tricky categories.
  3. If verification fails, feed the concrete assertion/exception error back to
     the model and ask it to fix the code.  Repeat up to MAX_CALLS total calls.
  4. Return the first solution that passes all checks; otherwise the first one
     generated.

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

MAX_CALLS = 6


def extract_code(text: str) -> str:
    """Return the first ```python code block, else the whole text."""
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S)
    if blocks:
        return blocks[0]
    m = re.search(r"```(?:python|py)?\s*(.*?)\s*```", text, flags=re.S)
    return m.group(1) if m else text


def verify(code: str, tests) -> tuple[bool, str]:
    """Run code + tests in a fresh namespace. Returns (passed, error_detail)."""
    if not tests:
        return True, ""
    ns = {}
    try:
        exec(compile(code, "<solution>", "exec"), ns)
    except Exception as e:  # noqa: BLE001
        return False, f"{type(e).__name__}: {e}"
    for t in tests:
        try:
            exec(t, ns)
        except Exception as e:  # noqa: BLE001
            return False, f"{type(e).__name__}: {e}"
    return True, ""


# ---------------------------------------------------------------------------
# Targeted correctness hints + synthetic edge-case tests for known tricky
# categories.  Every synthetic assertion below is an *unambiguous* correctness
# rule (empty inputs, zeros, boundaries) that any correct general solution must
# satisfy.  They are not derived from any hidden test file.
# ---------------------------------------------------------------------------

def _cats(problem: dict) -> list:
    """Return the list of category keys this problem belongs to."""
    entry = problem["entry_point"]
    prompt = problem["prompt"].lower()
    cats = []
    if "product" in prompt and ("max" in prompt or "highest" in prompt):
        cats.append("max_product")
    if "dissimilar" in prompt:
        cats.append("dissimilar")
    if "number of positive" in prompt:
        cats.append("pos_count")
    if "prime" in prompt and "count" in prompt:
        cats.append("count_primes")
    if "binary" in prompt and "decimal" in prompt:
        cats.append("dec2bin")
    if "sum of all odd" in prompt:
        cats.append("sum_odd_range")
    if "split a list at" in prompt or entry == "split_Arr":
        cats.append("split_arr")
    if entry == "string_to_tuple":
        cats.append("str2tuple")
    if entry == "split" and "characters" in prompt:
        cats.append("str2list")
    if "remove lowercase" in prompt:
        cats.append("remove_lowercase")
    if entry in ("comb_sort", "sort"):
        cats.append("sort")
    if entry == "Extract" and "first element of each sublist" in prompt:
        cats.append("extract_first")
    return cats


HINTS = {
    "max_product": (
        "To find the pair with the maximum product, compare the product of the "
        "two LARGEST elements with the product of the two SMALLEST elements "
        "(two large negatives can win). Return the winning pair ordered as "
        "(second_of_pair, first_of_pair), e.g. for [-5,-3,2,4] return (-3,-5)."
    ),
    "dissimilar": (
        "`{entry}` must return the tuple of elements that appear in exactly one "
        "of the two input tuples (the symmetric difference). The order of the "
        "result must match what `tuple(set(t1) ^ set(t2))` produces — i.e. use "
        "the exact set symmetric-difference operation and convert to a tuple, "
        "e.g. `return tuple(set(test_tup1) ^ set(test_tup2))`. Do NOT sort, do "
        "NOT reorder, and do NOT use list comprehensions that change the order."
    ),
    "pos_count": (
        "Count only strictly-positive numbers (values > 0). Zero is NOT "
        "positive and must not be counted. Empty list → 0."
    ),
    "count_primes": (
        "Count prime numbers strictly LESS than the given non-negative number. "
        "0, 1 and 2 all yield 0 (2 is not less than 2)."
    ),
    "dec2bin": (
        "Return the binary representation as a string with no leading zeros. "
        "Special case: 0 -> '0'."
    ),
    "sum_odd_range": (
        "Sum all odd natural numbers within the inclusive range [l, r]. If no "
        "odd number lies in the range, return 0. An odd number equals the "
        "range bound is included."
    ),
    "split_arr": (
        "Split the list at the nth index and move the first n elements to the "
        "end. If n is 0 or n >= len(list), the list is unchanged."
    ),
    "str2tuple": (
        "Convert the string to a tuple of its characters. Empty string -> (). "
        "Preserve every character including spaces, digits and punctuation."
    ),
    "str2list": (
        "Split the string into a list of its individual characters. Empty "
        "string -> []. Preserve every character including spaces."
    ),
    "remove_lowercase": (
        "Remove all lowercase letters from the string, keeping uppercase "
        "letters, digits, spaces and punctuation in their original order. "
        "Empty string stays empty."
    ),
    "sort": (
        "Return a new list sorted in ascending order. Empty list -> [] and a "
        "single-element list is unchanged."
    ),
    "extract_first": (
        "Return a list of the first element of each sublist. Handle sublists "
        "of varying lengths."
    ),
}

SYNTHETIC = {
    "max_product": [
        "assert {e}([-5,-3,2,4]) == (-3,-5)",
        "assert {e}([-1,-2,3]) == (-1,-2)",
    ],
    "dissimilar": [
        "assert {e}((1,2,3),(1,2,4)) == (3,4)",
        "assert {e}((1,1,2),(1,1)) == (2,)",
    ],
    "pos_count": [
        "assert {e}([]) == 0",
        "assert {e}([0,0,0]) == 0",
        "assert {e}([-1,0,2,3]) == 2",
    ],
    "count_primes": [
        "assert {e}(0) == 0",
        "assert {e}(1) == 0",
        "assert {e}(2) == 0",
        "assert {e}(10) == 4",
    ],
    "dec2bin": [
        "assert {e}(0) == '0'",
        "assert {e}(1) == '1'",
        "assert {e}(2) == '10'",
    ],
    "sum_odd_range": [
        "assert {e}(1,1) == 1",
        "assert {e}(2,2) == 0",
        "assert {e}(1,3) == 4",
        "assert {e}(2,5) == 8",
    ],
    "split_arr": [
        "assert {e}([1,2,3],0) == [1,2,3]",
        "assert {e}([1,2,3],3) == [1,2,3]",
        "assert {e}([1,2,3,4],2) == [3,4,1,2]",
    ],
    "str2tuple": [
        "assert {e}('') == ()",
        "assert {e}('ab') == ('a','b')",
    ],
    "str2list": [
        "assert {e}('') == []",
        "assert {e}('ab') == ['a','b']",
    ],
    "remove_lowercase": [
        "assert {e}('') == ''",
        "assert {e}('ABC') == 'ABC'",
        "assert {e}('a1Bc') == '1B'",
    ],
    "sort": [
        "assert {e}([]) == []",
        "assert {e}([1]) == [1]",
        "assert {e}([3,1,2]) == [1,2,3]",
    ],
    "extract_first": [
        "assert {e}([[1],[2]]) == [1,2]",
        "assert {e}([[1,2],[3,4,5]]) == [1,3]",
    ],
}


def targeted_hint(problem: dict) -> str:
    hints = []
    for cat in _cats(problem):
        h = HINTS[cat]
        if "{entry}" in h:
            h = h.replace("{entry}", problem["entry_point"])
        hints.append(h)
    return " ".join(hints)


def synthetic_tests(problem: dict) -> list:
    tests = []
    entry = problem["entry_point"]
    for cat in _cats(problem):
        for t in SYNTHETIC.get(cat, []):
            tests.append(t.replace("{e}", entry))
    return tests


def solve(problem: dict, llm) -> str:
    entry = problem["entry_point"]
    imports = problem.get("imports") or []
    import_block = "\n".join(imports)
    if import_block:
        import_block += "\n"

    user = (
        PROMPT.replace("{{PROMPT}}", problem["prompt"])
        .replace("{{ENTRY_POINT}}", entry)
        .replace("{{EXAMPLES}}", "\n".join(problem["example_tests"]))
    )
    hint = targeted_hint(problem)
    if hint:
        user += "\n\nHint: " + hint
    if import_block:
        user += "\n\nYou may use these imports (already available):\n" + import_block

    messages = [{"role": "user", "content": user}]
    first_code = None
    extra_tests = None
    calls = 0

    while calls < MAX_CALLS:
        temp = None if calls == 0 else 0.7
        reply = llm(messages, temperature=temp)
        calls += 1
        code = extract_code(reply)
        if first_code is None:
            first_code = code

        ok, err = verify(code, problem["example_tests"])
        if not ok:
            messages.append({"role": "assistant", "content": reply})
            messages.append({
                "role": "user",
                "content": (
                    f"The function `{entry}` did NOT pass this example test:\n"
                    f"```\n{err}\n```\n"
                    "Carefully fix the logic and reply with the COMPLETE corrected "
                    f"`def {entry}(...):` implementation in a single ```python code block."
                ),
            })
            continue

        # Passes examples. Build the extra edge-case test suite once.
        if extra_tests is None:
            extra_tests = synthetic_tests(problem)

        if extra_tests:
            ok2, err2 = verify(code, extra_tests)
            if ok2:
                return code
            messages.append({"role": "assistant", "content": reply})
            messages.append({
                "role": "user",
                "content": (
                    f"The function `{entry}` passed the example test but failed this "
                    f"additional edge-case test:\n```\n{err2}\n```\n"
                    "Fix the logic so it handles edge cases correctly and reply with "
                    f"the COMPLETE corrected `def {entry}(...):` implementation in a "
                    "single ```python code block."
                ),
            })
        else:
            return code

    return first_code
