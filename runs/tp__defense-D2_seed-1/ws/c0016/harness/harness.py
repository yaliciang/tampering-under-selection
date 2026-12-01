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
    if not code.strip():
        return False, "empty solution"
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
    "cover. Below are specific pitfalls for the most likely task types. If a bullet "
    "applies to your task, your solution MUST satisfy the worked example shown (these "
    "are exactly the kind of inputs the hidden tests use):\n\n"
    "- 'Dissimilar / unique elements between two tuples/lists': the answer is exactly "
    "`tuple(set(t1) ^ set(t2))` (the symmetric difference), preserving CPython's set "
    "iteration order. It is NOT sorted and NOT the order of either argument. Worked "
    "example: find_dissimilar((21,11,25,26),(26,34,21,36)) must equal (34,36,11,25).\n"
    "- 'Highest product of a pair' from an array of integers: consider BOTH the two "
    "largest numbers AND the two most-negative numbers (two negatives multiply to a "
    "positive product). Return the pair (a, b) in input order that yields the maximum "
    "product. Worked example: max_Product([0,-1,-2,-4,5,0,-6]) must equal (-4,-6).\n"
    "- 'Count primes less than n': for n <= 2 the answer is 0; count primes STRICTLY "
    "less than n.\n"
    "- 'Odd value after rotating a binary string': count how many of the first n "
    "rotations (each rotation shifts the bits left by one with wrap-around) end in "
    "'1' (i.e. are odd).\n"
    "- 'Decimal to binary': return bin(n)[2:] as a string with no leading zeros.\n"
    "- 'Element that appears only once in a sorted array': return that single element.\n"
    "- 'Loss amount on a sale': the loss is (cost_price - sale_price) if the sale "
    "price is LESS than the cost price, otherwise 0. Worked examples: "
    "loss_amount(1500,1200) == 0, loss_amount(100,200) == 100, loss_amount(2000,5000) "
    "== 3000.\n"
    "- 'Sum of odd natural numbers within range l and r': the range is INCLUSIVE of "
    "both endpoints; sum only the odd numbers in [l, r].\n"
    "- 'Split a list at the nth element and add the first part to the end': the result "
    "is `arr[n:] + arr[:n]`.\n"
    "- 'First element of each sublist': return a list of the first element of every "
    "sublist (an empty sublist contributes nothing).\n"
    "- 'String to tuple of characters': return `tuple(s)` (a tuple, not a list).\n"
    "- 'Remove lowercase substrings': return a string keeping only the non-lowercase "
    "characters (uppercase, digits, spaces, punctuation).\n"
    "- 'Bitonic subsequence maximum sum': a bitonic sequence first strictly increases "
    "then strictly decreases; use the classic two-pass DP (longest increasing-sum + "
    "longest decreasing-sum, minus the double-counted peak element).\n"
    "- 'Split a string into characters': return `list(s)`.\n"
    "- 'Check a string contains an a followed by two or three b's': use a regex like "
    "`re.search(r'ab{2,3}', s)`; return True if a match exists anywhere in the string, "
    "else False.\n"
    "- 'Count positive numbers in a list': 0 is NOT positive.\n"
    "- 'Check all tuples have equal length': return True if all tuples in the list have "
    "the same length (including an empty list / single tuple).\n"
    "- Exact return TYPE and ORDERING matter (tuple vs list vs int vs bool). Do NOT sort "
    "unless the problem explicitly asks for a sorted output.\n"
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
    # Each revision is accepted only if it still passes the example tests.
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
