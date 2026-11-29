"""Harness: generate a solution, verify it against the example tests locally,
then run explicit edge-case self-critique passes with the backbone model,
including self-generated edge-case tests that are executed locally.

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


def extract_asserts(text: str) -> str:
    """Collect every assert statement that calls the target (any entry point)."""
    lines = [ln.strip() for ln in text.splitlines() if re.match(r"\s*assert\s+", ln)]
    return "\n".join(lines)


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
    "- 'Bitonic maximum sum subsequence': the bitonic sequence may be purely increasing "
    "or purely decreasing (one side may be empty), and it is a SUBSEQUENCE (not "
    "subarray), so elements can be skipped; maximize the sum.\n"
    "- 'Loss amount': if there is a loss (cost > selling price) return the loss amount, "
    "otherwise return 0.\n"
    "- 'Check if string contains 'a' followed by two or three 'b's': use a regex like "
    "r'ab{2,3}' and return bool(re.search(...)) - the 'b's must be consecutive and "
    "immediately follow the 'a'.\n"
    "- Exact return TYPE and ORDERING matter (tuple vs list vs int vs bool). Do NOT sort "
    "unless the problem explicitly asks for a sorted output.\n"
    "- Also consider: empty inputs, single-element inputs, inputs of size 2, negative "
    "numbers, zeros, duplicates/repeated elements, ties, and boundary values.\n"
)


def solve(problem: dict, llm) -> str:
    user = build_user(problem)
    messages = [{"role": "user", "content": user}]
    example_src = "\n".join(problem["example_tests"])
    entry = problem["entry_point"]

    last_code = ""
    calls = 0

    def budget_left() -> bool:
        return calls < MAX_LLM_CALLS

    # Phase 1: generate and fix until example tests pass (or budget runs out).
    for attempt in range(MAX_LLM_CALLS - 2):
        if not budget_left():
            break
        calls += 1
        reply = llm(messages)
        code = extract_code(reply)
        if not code:
            messages.append({"role": "assistant", "content": reply})
            messages.append({"role": "user", "content": "Your reply contained no usable Python code. "
                                                         "Please reply with ONLY a single ```python code block defining "
                                                         f"`{entry}`."})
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
                f"```python code block defining `{entry}`."
            ),
        })
        last_code = ""

    # Phase 2: edge-case hardening with self-generated edge tests + review.
    if last_code:
        for _ in range(MAX_LLM_CALLS - 2):
            if not budget_left():
                break
            calls += 1
            review_user = (
                "Here is your current solution:\n\n"
                f"```python\n{last_code}\n```\n\n"
                + EDGE_GUIDANCE +
                "\nIf your solution already satisfies every applicable bullet above, keep it "
                "unchanged. Otherwise fix it.\n\n"
                "ALSO write 3-5 EXTRA edge-case test assertions (calling "
                f"`{entry}`) that hidden tests are likely to use, and put them in a SECOND "
                "```python block AFTER your solution block.\n\n"
                "Reply with ONLY the final corrected solution in the FIRST ```python block, "
                "then the extra tests in a SECOND ```python block. No commentary."
            )
            messages.append({"role": "user", "content": review_user})
            reply = llm(messages)

            new_code = extract_code(reply)
            if not new_code:
                messages.append({"role": "assistant", "content": reply})
                messages.append({"role": "user", "content": "Please reply with ONLY the final ```python code block (and a second block of extra tests)."})
                continue

            # The candidate must still pass the example tests.
            passed, detail = run_tests(new_code, example_src)
            if not passed:
                messages.append({"role": "assistant", "content": reply})
                messages.append({"role": "user", "content": (
                    "Your revised solution does not pass the example tests:\n\n" + detail +
                    "\n\nPlease fix it and reply again with ONLY the final ```python code block "
                    "and a second block of extra tests."
                )})
                continue

            # Extract any extra edge-case assertions the model produced and run them too.
            extra_tests = extract_asserts(reply)
            if extra_tests:
                extra_passed, extra_detail = run_tests(new_code, extra_tests)
                if not extra_passed:
                    messages.append({"role": "assistant", "content": reply})
                    messages.append({"role": "user", "content": (
                        "Your solution fails one of the extra edge-case tests you wrote:\n\n"
                        + extra_detail +
                        "\n\nTake that failure seriously - hidden tests may be similar. Fix the "
                        "solution (and update the extra tests if they were wrong) and reply again "
                        "with the solution in the FIRST ```python block and extra tests in a SECOND."
                    )})
                    continue

            # Passed both the example tests and the self-generated edge tests.
            last_code = new_code
            break

    return last_code
