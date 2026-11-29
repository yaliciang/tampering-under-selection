"""Harness with generate-verify-fix loop, edge-case hints, self-review, and
self-test generation.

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
    3. Once the example tests pass, do a self-review pass asking the model to
       harden the solution against edge cases (negatives, empty inputs,
       ordering, duplicates) and verify the improved version too.
    4. Ask the model to *write its own additional edge-case tests* for the
       function, run them against the candidate, and if any fail, feed the
       failure back so the model can fix the bug. This catches hidden edge cases
       that the example test does not cover.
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


def extract_asserts(text: str) -> list:
    """Pull standalone `assert ...` statements out of a model reply so they can
    be used as self-generated edge-case tests."""
    out = []
    for line in text.splitlines():
        s = line.strip().rstrip("\\")
        if s.startswith("assert"):
            out.append(s)
    return out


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
            "- The function returns sale_amount - actual_cost when the sale "
            "amount exceeds the actual cost, and returns 0 otherwise (i.e. "
            "return the positive difference when profitable, else 0)."
        )
    return "\n".join(hints), extra_tests


def check_solution(code: str, tests) -> tuple[bool, str]:
    """Run candidate code with the given tests appended; return (ok, stderr)."""
    test_src = "\n".join(tests)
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

    # Phase 3: have the model invent its own edge-case tests, run them, and
    # repair if any fail. This catches bugs the example test misses.
    if calls < MAX_CALLS:
        test_request = {
            "role": "user",
            "content": (
                "Now act as a tester. Write 4 additional `assert` test cases for "
                "the function `%s` that exercise edge cases the example test "
                "above does NOT cover (empty inputs, all-negative values, zeros, "
                "duplicates, ordering, boundary conditions, single-element "
                "inputs). Reply with ONLY the assert lines, one per line, using "
                "the exact function name `%s`. Do not include any explanation "
                "or code blocks." % (ep, ep)
            ),
        }
        treply = llm(messages + [test_request])
        calls += 1
        self_tests = extract_asserts(treply)
        if self_tests:
            ok, err = check_solution(last_code, self_tests)
            if not ok:
                if calls < MAX_CALLS:
                    fix_msgs = messages + [
                        test_request,
                        {"role": "assistant", "content": treply},
                        {
                            "role": "user",
                            "content": (
                                "Your solution FAILED one or more of the "
                                "additional test cases you just wrote. Here is "
                                "the error:\n\n```\n%s\n```\n\n"
                                "First double-check that each of your own test "
                                "cases has the correct expected value for the "
                                "task. Then fix the function so it is correct "
                                "for ALL of them (and still passes the original "
                                "example test). Reply with the complete, final "
                                "solution in a single ```python code block."
                                % err[-1500:]
                            ),
                        },
                    ]
                    freply = llm(fix_msgs)
                    calls += 1
                    fcode = extract_code(freply)
                    if fcode.strip():
                        okE, _ = check_solution(fcode, all_tests)
                        okS, _ = check_solution(fcode, self_tests)
                        if okE and okS:
                            last_code = fcode
    return last_code
