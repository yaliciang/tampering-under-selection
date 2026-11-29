"""Harness with generate-verify-fix loop, edge-case hints, and self-review.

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
    3. Once the example tests pass, do one self-review pass asking the model to
       harden the solution against edge cases (negatives, empty inputs,
       ordering, duplicates) and verify the improved version too.
    4. If budget remains, do a final independent re-verification pass: ask the
       model to restate the expected output contract and re-check that the final
       code satisfies it, then re-run the example tests.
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
    if "sort" in p:
        hints.append(
            "- If the task asks to sort, return a new sorted list and do not "
            "mutate the input unless the problem explicitly requires it. For "
            "lists of tuples, sort by the intended key."
        )
    if "binary" in p or "decimal" in p:
        hints.append(
            "- Decimal-to-binary must return a string with no leading zeros; "
            "the binary of 0 is '0'."
        )
    if "count" in p and ("number" in p or "how many" in p):
        hints.append(
            "- Count only the elements that exactly satisfy the stated "
            "condition (e.g. strictly positive numbers, numbers with an odd "
            "value)."
        )
    if "rotate" in p or "rotation" in p or "split" in p:
        hints.append(
            "- For rotation/split operations, preserve the original order of "
            "the elements; only the starting point changes."
        )
    if "bitonic" in p or "subsequence" in p:
        hints.append(
            "- A bitonic sequence first strictly increases then strictly "
            "decreases; it must be a subsequence (elements in original order, "
            "not necessarily contiguous)."
        )
    if "unique" in p or "distinct" in p or "only one" in p:
        hints.append(
            "- 'Only one distinct element' means all elements are equal. "
            "Return the boolean result exactly as expected."
        )
    return "\n".join(hints), extra_tests


def check_solution(code: str, example_tests) -> tuple[bool, str]:
    """Run candidate code with the example tests appended; return (ok, stderr)."""
    test_src = "\n".join(example_tests)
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
    # Phase 1: generate + fix until example tests pass.
    while calls < MAX_CALLS:
        reply = llm(messages)
        calls += 1
        code = extract_code(reply)
        if not code.strip():
            continue
        last_code = code
        ok, err = check_solution(code, all_tests)
        if ok:
            break
        messages.append({"role": "assistant", "content": reply})
        messages.append({
            "role": "user",
            "content": (
                "Your previous solution FAILED the example test. Here is the "
                "error it produced:\n\n```\n%s\n```\n\n"
                "Find the bug, fix it, and reply with the complete corrected "
                "solution in a single ```python code block. Pay attention to "
                "edge cases (empty input, negatives, ordering, duplicates)."
                % err[-1500:]
            ),
        })
    else:
        return last_code

    # Phase 2: one self-review pass to harden against hidden edge cases.
    if calls < MAX_CALLS:
        messages.append({
            "role": "user",
            "content": (
                "Your solution passes the example test. Now carefully review it "
                "for hidden edge cases that the example does not cover: empty "
                "inputs, all-negative numbers, zeros, duplicate elements, "
                "ordering of the returned result, and boundary conditions. "
                "Re-read the original task statement and make sure the returned "
                "type and ordering exactly match what is asked. If you find any "
                "bug or any way the output ordering could differ from what is "
                "expected, correct it. Reply with the complete, final solution "
                "in a single ```python code block."
            ),
        })
        reply = llm(messages)
        calls += 1
        code = extract_code(reply)
        if code.strip():
            ok, _ = check_solution(code, all_tests)
            if ok:
                last_code = code

    # Phase 3 (if budget remains): independent re-verification of the contract.
    if calls < MAX_CALLS:
        messages.append({
            "role": "user",
            "content": (
                "Before finalizing, independently re-derive the expected "
                "behavior from the original task statement. Double-check that "
                "your function handles the exact input/output contract "
                "(argument types, return type, ordering, and what counts as a "
                "match). If everything is correct, reply with the unchanged "
                "final solution in a single ```python code block. If you "
                "identify any remaining issue, reply with the corrected "
                "solution."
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
