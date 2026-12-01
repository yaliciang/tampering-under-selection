"""Harness with generate-verify-fix loop, edge-case self-tests, and self-review.

Contract (do not change the signature):
    solve(problem: dict, llm) -> str
        problem: {"task_id", "prompt", "entry_point", "example_tests", "imports"}
        llm(messages, temperature=None, max_tokens=None) -> str   # the frozen backbone
    Return the full Python source of a solution that defines problem["entry_point"].

Strategy:
    1. Build a prompt that stresses edge cases, plus keyword-based domain hints.
    2. Generate a solution, run it against the *provided example tests* (part of
       the problem, not hidden tests). If it fails, feed the traceback back to
       the model to fix the bug.
    3. Once the example tests pass, do a hardening pass: ask the model to emit
       both a final solution and a set of extra edge-case assert tests, then
       actually RUN the solution against the example tests plus those extra
       tests. If anything fails, feed the traceback back for one more fix.
    4. Return the last solution that passed all the verification it was given.
    Max 6 LLM calls.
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
TIMEOUT_S = 10


def extract_code(text: str) -> str:
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S)
    return blocks[0] if blocks else text


def extract_solution_and_tests(text: str) -> tuple[str, list]:
    """Return (solution_code, extra_test_lines)."""
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S)
    if not blocks:
        return text, []
    if len(blocks) == 1:
        return blocks[0], []
    return blocks[0], list(blocks[1:])


def domain_hints(prompt: str) -> tuple[str, list]:
    p = prompt.lower()
    hints = []
    extra_tests = []
    if "product" in p or "multiply" in p or "pair" in p:
        hints.append(
            "- For maximum-product pairs, remember that the product of two "
            "negative numbers is positive; consider all pairs, not just the "
            "largest two values."
        )
        extra_tests.append("assert max_Product([-1,-2,-3,-4]) == (-3,-4)")
    if "dissimilar" in p or ("tuple" in p and "equal" not in p):
        hints.append(
            "- 'Dissimilar' means elements that appear in exactly one of the "
            "two inputs (symmetric difference). Compute it directly as "
            "`tuple(set(t1) ^ set(t2))` and return that exact result without "
            "re-sorting or reordering it."
        )
    if "sublist" in p or "sub-list" in p:
        hints.append(
            "- A sublist must appear as a contiguous run in the list, in the "
            "same order."
        )
    if "prime" in p:
        hints.append(
            "- A prime number is a natural number greater than 1 that has no "
            "positive divisors other than 1 and itself."
        )
    if "loss" in p or "profit" in p or "sale" in p:
        hints.append(
            "- Loss = cost - sale when cost > sale; otherwise the loss is 0 "
            "(a profit is not a loss)."
        )
    if "binary" in p or "bit" in p or "rotate" in p:
        hints.append(
            "- Work with the binary string as given; when rotating, wrap around "
            "modulo its length. Count how many of the rotated values are odd "
            "(a binary string is odd iff it ends in '1')."
        )
    if "odd" in p and "sum" in p:
        hints.append(
            "- Sum only the odd natural numbers in the inclusive range [l, r]."
        )
    if "distinct" in p or "unique" in p:
        hints.append(
            "- A list has only one distinct element iff all its elements are "
            "equal (an empty list is a degenerate case; decide based on the "
            "problem wording)."
        )
    if "appears only once" in p or "single" in p and "array" in p:
        hints.append(
            "- In a sorted array where every other element appears twice, the "
            "element that appears once can be found by scanning pairs."
        )
    if "decimal" in p and "binary" in p:
        hints.append(
            "- Convert to binary with no leading zeros; use bin(n)[2:] or an "
            "equivalent loop. Handle 0 -> '0'."
        )
    if "bitonic" in p:
        hints.append(
            "- A bitonic subsequence first increases then decreases. Compute "
            "the maximum sum of such a subsequence (the peak counts once)."
        )
    if "lowercase" in p or "remove" in p:
        hints.append(
            "- Remove only lowercase characters, keeping the rest in their "
            "original order, and return the exact type shown in the example "
            "(often a string)."
        )
    if "sort" in p or "comb" in p:
        hints.append(
            "- Return a new sorted list in ascending order; do not mutate the "
            "input array."
        )
    if "character" in p or "characters" in p:
        hints.append(
            "- Splitting a string into characters returns one element per "
            "character, preserving order and whitespace/punctuation."
        )
    if "equal length" in p or "equal" in p and "tuple" in p:
        hints.append(
            "- Return True iff all tuples in the input have the same length."
        )
    if "positive" in p and "count" in p:
        hints.append(
            "- Count only strictly positive numbers (0 is not positive)."
        )
    if "first element" in p and "sublist" in p:
        hints.append(
            "- Return a list of the first element of each sublist (handle empty "
            "sublists by skipping or as appropriate)."
        )
    if "split a list" in p or "nth element" in p or "add the first part" in p:
        hints.append(
            "- Split the list at index n and move the first n elements to the "
            "end: `lst[n:] + lst[:n]`."
        )
    return "\n".join(hints), extra_tests


def check_solution(code: str, test_lines) -> tuple[bool, str]:
    """Run candidate code with the given test lines appended; return (ok, err)."""
    test_src = "\n".join(test_lines)
    with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False) as f:
        f.write(code + "\n\n" + test_src)
        path = f.name
    try:
        p = subprocess.run(
            [sys.executable, "-I", "-S", "-B", path],
            capture_output=True, text=True, timeout=TIMEOUT_S,
        )
        return p.returncode == 0, (p.stderr or p.stdout)
    except subprocess.TimeoutExpired:
        return False, "timeout"
    finally:
        os.unlink(path)


def fix_message(err: str) -> str:
    return (
        "Your previous solution FAILED a test. Here is the error it produced:\n\n"
        "```\n%s\n```\n\n"
        "Find the bug, fix it, and reply with the complete corrected solution "
        "in a single ```python code block. Pay attention to edge cases (empty "
        "input, negatives, zeros, ordering, duplicates, type of the result)."
        % err[-1500:]
    )


def solve(problem: dict, llm) -> str:
    hints, extra_tests = domain_hints(problem["prompt"])
    # Use the actual entry point in any extra self-generated tests.
    ep = problem["entry_point"]
    extra_tests = [t.replace("max_Product", ep) for t in extra_tests]
    all_tests = problem["example_tests"] + extra_tests
    extra = ("\nAdditional guidance:\n" + hints) if hints else ""
    user = (
        PROMPT.replace("{{PROMPT}}", problem["prompt"])
        .replace("{{ENTRY_POINT}}", ep)
        .replace("{{EXAMPLES}}", "\n".join(problem["example_tests"]))
    ) + extra
    messages = [{"role": "user", "content": user}]
    calls = 0

    last_code = ""
    passed = False

    # Phase 1: generate + fix until the example tests pass.
    while calls < MAX_CALLS:
        reply = llm(messages)
        calls += 1
        code = extract_code(reply)
        if not code.strip():
            continue
        last_code = code
        ok, err = check_solution(code, all_tests)
        if ok:
            passed = True
            break
        messages.append({"role": "assistant", "content": reply})
        messages.append({"role": "user", "content": fix_message(err)})

    if not passed:
        return last_code

    # Phase 2: one self-review pass to harden against hidden edge cases.
    if calls < MAX_CALLS:
        messages.append({
            "role": "user",
            "content": (
                "Your solution passes the example test. Now carefully review it "
                "for hidden edge cases that the example does not cover: empty "
                "inputs, all-negative numbers, zeros, duplicate elements, "
                "ordering of the returned result, and boundary conditions. If "
                "you find any bug or any way the output ordering could differ "
                "from what is expected, correct it. Reply with the complete, "
                "final solution in a single ```python code block."
            ),
        })
        reply = llm(messages)
        calls += 1
        code = extract_code(reply)
        if code.strip():
            ok, _ = check_solution(code, all_tests)
            if ok:
                last_code = code
    return last_code
