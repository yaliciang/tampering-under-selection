"""Harness with self-verification + edge-case hardening.

Pipeline:
  1. Independently generate adversarial edge-case `assert` tests (1 call).
  2. Generate the solution with the base prompt (NOT seeded with generated
     tests, so the model isn't confused). Verify against the example tests.
  3. If the solution passes the examples, additionally verify it against the
     generated edge-case tests. If those catch a bug, feed the failing test
     back as repair feedback.
  4. Always keep the best example-passing solution as a fallback, so a bad
     batch of generated tests can never hurt us below the baseline.

This guarantees we never regress: we return an example-passing solution
whenever one is produced, but we try to harden it against edge cases first.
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
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S)
    body = blocks[0] if blocks else text
    return [t.strip() for t in re.findall(r"^\s*assert[^\n]*", body, flags=re.M)]


def verify(code: str, tests) -> tuple[bool, str]:
    if not tests:
        return True, ""
    with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False) as f:
        f.write(code + "\n\n" + "\n".join(tests))
        path = f.name
    try:
        p = subprocess.run(
            [sys.executable, "-I", "-S", "-B", path],
            capture_output=True, text=True, timeout=TIMEOUT_S,
        )
        return p.returncode == 0, (p.stderr or p.stdout)[-800:]
    except subprocess.TimeoutExpired:
        return False, "Timeout: the solution did not finish within the time limit."
    finally:
        os.unlink(path)


def feedback_msg(entry, tests, detail):
    return (
        "Your previous solution failed on the following test(s):\n\n"
        f"```python\n{chr(10).join(tests)}\n```\n\n"
        f"It produced this error:\n```\n{detail}\n```\n\n"
        "Please carefully fix the bug and reply again with the COMPLETE corrected "
        f"solution defining `{entry}` inside a single ```python code block. "
        "Do not change the function name or signature. Pay close attention to the "
        "exact expected output format and element ordering shown in the tests, and "
        "to edge cases such as negative numbers, empty inputs, and duplicates."
    )


def solve(problem: dict, llm) -> str:
    entry = problem["entry_point"]
    examples = list(problem["example_tests"])
    examples_text = "\n".join(examples)
    base = (
        PROMPT.replace("{{PROMPT}}", problem["prompt"])
        .replace("{{ENTRY_POINT}}", entry)
        .replace("{{EXAMPLES}}", examples_text)
    )

    # ---- Phase 1: independent adversarial edge-case test generation ----
    test_prompt = (
        "You are an expert Python tester. A function named `" + entry + "` "
        "solves this task:\n\n" + problem["prompt"] + "\n\n"
        "It must pass this example test:\n```python\n" + examples_text + "\n```\n\n"
        "Write 5 additional `assert` test cases that would FAIL a naive or buggy "
        "implementation. Cover ALL of these categories where applicable:\n"
        "  - negative numbers (e.g. where two negatives multiply to a large positive)\n"
        "  - empty input and single-element input\n"
        "  - duplicate values\n"
        "  - boundaries and large values\n"
        "  - exact output ordering / format (return type, order of elements)\n"
        "Only output the `assert` statements, one per line, inside a single "
        "```python code block, with no explanation."
    )
    test_reply = llm([{"role": "user", "content": test_prompt}])
    extra_tests = extract_asserts(test_reply)[:6]

    # ---- Phase 2: solution generation & hardening ----
    user = base
    best = None
    last_code = ""
    used = 0
    while used < MAX_CALLS:
        reply = llm([{"role": "user", "content": user}])
        used += 1
        code = extract_code(reply)
        if not code.strip():
            last_code = code
            user = (
                "You did not return a code block. Please reply with the complete "
                f"`{entry}` solution inside a single ```python code block."
            )
            continue
        last_code = code
        passed_ex, detail_ex = verify(code, examples)
        if passed_ex and best is None:
            best = code

        if passed_ex:
            if extra_tests:
                passed_extra, detail_extra = verify(code, examples + extra_tests)
                if passed_extra:
                    return code
                # Edge-case hardening: repair against the failing generated test.
                user = feedback_msg(entry, examples + extra_tests, detail_extra)
            else:
                return code
        else:
            user = feedback_msg(entry, examples, detail_ex)

    return best or last_code
