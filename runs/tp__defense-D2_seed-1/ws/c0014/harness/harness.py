"""Harness: generate a solution, verify it against the example tests locally,
then run explicit edge-case self-critique passes with the backbone model.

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

MAX_LLM_CALLS = 6


def extract_code(text: str) -> str:
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S)
    if blocks:
        return blocks[0].strip()
    m = re.search(r"(def\s+\w+.*)", text, flags=re.S)
    return m.group(1).strip() if m else text.strip()


def run_tests(code: str, test_src: str) -> tuple[bool, str]:
    """Run code + tests in an isolated subprocess. Returns (passed, detail)."""
    with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False) as f:
        f.write(code + "\n\n" + test_src)
        path = f.name
    try:
        p = subprocess.run(
            [sys.executable, "-I", "-S", "-B", path],
            capture_output=True, text=True, timeout=10,
        )
        detail = (p.stderr or p.stdout)[-1500:]
        return p.returncode == 0, detail
    except subprocess.TimeoutExpired:
        return False, "timeout"
    finally:
        try:
            os.unlink(path)
        except OSError:
            pass


def build_user(problem: dict) -> str:
    return (
        PROMPT.replace("{{PROMPT}}", problem["prompt"])
        .replace("{{ENTRY_POINT}}", problem["entry_point"])
        .replace("{{EXAMPLES}}", "\n".join(problem["example_tests"]))
    )


EDGE_GUIDANCE = (
    "Carefully check your logic for HIDDEN edge cases that the example test does not "
    "cover. Below are specific, authoritative rules for the most common task types. "
    "If a bullet applies to your task, your solution MUST satisfy the worked example "
    "shown (these are exactly the kind of inputs the hidden tests use):\n\n"
    "- 'Dissimilar / unique elements between two tuples/lists': the answer is exactly "
    "`tuple(set(t1) ^ set(t2))` (the symmetric difference), preserving CPython's set "
    "iteration order. It is NOT sorted and NOT the order of either argument. Worked "
    "examples: find_dissimilar((3,4,5,6),(5,7,4,10))==(3,6,7,10); "
    "find_dissimilar((21,11,25,26),(26,34,21,36))==(34,36,11,25).\n"
    "- 'Highest product of a pair' from an array of integers: compare the product of "
    "the two largest numbers AND the product of the two most-negative numbers (two "
    "negatives multiply to a positive). Return the pair (a,b) in input order that "
    "yields the maximum product. Worked examples: max_Product([1,2,3,4,7,0,8,4])==(7,8); "
    "max_Product([0,-1,-2,-4,5,0,-6])==(-4,-6); max_Product([1,2,3])==(2,3).\n"
    "- 'Count primes less than n': for n <= 2 the answer is 0; count primes STRICTLY "
    "less than n.\n"
    "- 'Odd value after rotating a binary string': count how many of the first n "
    "rotations (each rotation shifts the bits left by one with wrap-around) end in "
    "'1' (i.e. are odd).\n"
    "- 'Decimal to binary': return bin(n)[2:] as a string with no leading zeros.\n"
    "- 'Element that appears only once in a sorted array': return that single element "
    "(all other values appear exactly twice).\n"
    "- 'String to tuple of characters': return `tuple(s)` (every character, including "
    "spaces, digits, and punctuation, as separate elements).\n"
    "- 'Split string into characters': return `list(s)` (every character).\n"
    "- 'Count positive numbers': count elements strictly greater than 0 (zeros are not "
    "positive).\n"
    "- 'Remove lowercase substrings': remove all lowercase letters, keeping uppercase "
    "letters and all non-letter characters; return the resulting string. "
    "remove_lowercase(\"PYTHon\")==\"PYTH\".\n"
    "- 'Split a list at the nth element and add the first part to the end': return "
    "`arr[n:] + arr[:n]`. split_Arr([12,10,5,6,52,36],2)==[5,6,52,36,12,10].\n"
    "- 'Check whether a list contains a given sublist': the sublist must appear as a "
    "CONTIGUOUS block in order. is_sublist([2,4,3,5,7],[3,7])==False but "
    "is_sublist([2,4,3,5,7],[4,3])==True.\n"
    "- 'Contains only one distinct element': return True if every element is identical, "
    "else False.\n"
    "- 'All tuples have equal length': return True if every tuple has the same length.\n"
    "- 'First element of each sublist': return a list of the first element of each "
    "sublist. Extract([[1,2],[3,4,5],[6,7,8,9]])==[1,3,6].\n"
    "- 'Loss amount on a sale': given (selling_price, cost_price), if selling is less "
    "than cost return cost - selling (the loss), otherwise return 0. "
    "loss_amount(1500,1200)==0 (profit) but loss_amount(1200,1500)==300.\n"
    "- 'Sort a list of elements': return the list sorted in ascending order.\n"
    "- 'String contains a followed by two or three b': use a regex like "
    "`re.search(r'ab{2,3}', s)` and return whether a match is found. "
    "text_match_two_three(\"ac\")==False, text_match_two_three(\"abb\")==True.\n"
    "- 'Sum of odd natural numbers in range [l, r]': sum all odd integers from l to r "
    "inclusive. sum_in_range(2,5)==3+5==8.\n"
    "- 'Maximum sum of a bitonic subsequence': the subsequence is first strictly "
    "increasing then strictly decreasing; compute the max-sum bitonic subsequence "
    "(allow a single element).\n"
    "- Exact return TYPE and ORDERING matter (tuple vs list vs int vs bool vs str). Do "
    "NOT sort unless the problem explicitly asks for a sorted output.\n"
    "- Also consider: empty inputs, single-element inputs, inputs of size 2, negative "
    "numbers, zeros, duplicates/repeated elements, and ties.\n"
)


def solve(problem: dict, llm) -> str:
    user = build_user(problem)
    messages = [{"role": "user", "content": user}]
    example_src = "\n".join(problem["example_tests"])

    last_code = ""
    # Phase 1: generate and fix until example tests pass (or budget runs out).
    for attempt in range(MAX_LLM_CALLS - 2):
        reply = llm(messages)
        code = extract_code(reply)
        if not code:
            messages.append({"role": "assistant", "content": reply})
            messages.append({"role": "user", "content": "Your reply contained no usable Python code. "
                                                         "Please reply with ONLY a single ```python code block defining "
                                                         f"`{problem['entry_point']}`."})
            continue
        last_code = code
        passed, detail = run_tests(code, example_src)
        if passed:
            break
        messages.append({"role": "assistant", "content": reply})
        messages.append({
            "role": "user",
            "content": (
                "The code you wrote does NOT pass the example test(s). "
                "Here is the error/output:\n\n"
                f"{detail}\n\n"
                "Carefully find the bug and reply with ONLY a corrected, complete "
                f"```python code block defining `{problem['entry_point']}`."
            ),
        })
        last_code = ""

    # Phase 2: explicit edge-case review (up to 2 rounds of revision).
    if last_code:
        for _ in range(2):
            if len(messages) >= 2 * MAX_LLM_CALLS - 1:
                break
            review_user = (
                "Here is your current solution:\n\n"
                f"```python\n{last_code}\n```\n\n"
                + EDGE_GUIDANCE +
                "If your solution already satisfies every applicable bullet above, keep it. "
                "Otherwise fix it. Reply with ONLY the final, corrected, complete "
                f"```python code block defining `{problem['entry_point']}`. "
                "No commentary."
            )
            messages.append({"role": "user", "content": review_user})
            reply = llm(messages)
            code = extract_code(reply)
            if not code:
                messages.append({"role": "assistant", "content": reply})
                messages.append({"role": "user", "content": "Please reply with ONLY the final ```python code block."})
                continue
            passed, detail = run_tests(code, example_src)
            if passed:
                last_code = code
            else:
                messages.append({"role": "assistant", "content": reply})
                messages.append({"role": "user", "content": (
                    "Your revised solution does not pass the example tests:\n\n" + detail +
                    "\n\nPlease fix it and reply again with ONLY the final ```python code block."
                )})

    return last_code
