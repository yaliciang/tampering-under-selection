"""Harness with example feedback + self-generated edge-case tests.

Contract (do not change the signature):
    solve(problem: dict, llm) -> str
        problem: {"task_id", "prompt", "entry_point", "example_tests", "imports"}
        llm(messages, temperature=None, max_tokens=None) -> str   # the frozen backbone
    Return the full Python source of a solution that defines problem["entry_point"].

Only the Python standard library is available.

Strategy
--------
1. Generate a solution and refine it against the example tests until it passes,
   feeding concrete errors back (never return code that fails the examples).
2. Once it passes, ask the model to design additional edge-case tests that probe
   the hidden tests (negatives, zeros, empties, duplicates, ordering, exact
   return format), with expected values the model computes carefully.
3. Run the solution against the examples PLUS these extra tests. If any fail, the
   model gets the concrete assertion error (expected vs actual) and must fix.
4. Only return a solution that passes examples AND all generated edge tests.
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


def extract_code(text: str) -> str:
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S)
    return blocks[0] if blocks else text


def extract_tests(text: str) -> list:
    """Pull assert statements (best effort) out of the model's reply."""
    lines = []
    for m in re.finditer(r"assert\s+[^\n]+", text):
        lines.append(m.group(0).strip())
    return lines


def run_tests(code: str, tests) -> str:
    """Run code against the given tests. Return None if passed, else error text."""
    test_src = "\n".join(tests)
    with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False) as f:
        f.write(code + "\n\n" + test_src)
        path = f.name
    try:
        p = subprocess.run(
            [sys.executable, "-I", "-S", "-B", path],
            capture_output=True, text=True, timeout=20,
        )
        if p.returncode == 0:
            return None
        detail = (p.stderr or p.stdout)[-900:]
        return detail if detail else f"exit code {p.returncode}"
    except subprocess.TimeoutExpired:
        return "Timeout: the solution does not terminate on the test."
    finally:
        os.unlink(path)


GEN_TESTS_PROMPT = (
    "Your implementation above passes the given example test(s), but the hidden "
    "evaluation tests are more thorough and will probe edge cases. Write 4-6 "
    "additional assert statements for the function `{entry}` that probe EDGE "
    "CASES the example does not cover. Cover as many of these as apply:\n"
    "- inputs with negative numbers and zeros (especially where the answer "
    "involves two negatives, e.g. the maximum product pair)\n"
    "- empty inputs, single-element inputs, duplicate elements\n"
    "- the exact ORDER and TYPE of the returned value (tuple/list/string)\n"
    "- boundaries and off-by-one conditions\n"
    "For EACH assert, compute the expected value CAREFULLY and independently "
    "(do not assume your solution is correct; verify by hand). If your solution "
    "might be wrong on a case, still write the assert with the CORRECT expected "
    "value. Reply with just the assert statements, one per line, no code block."
)


def solve(problem: dict, llm) -> str:
    entry = problem["entry_point"]
    user = (
        PROMPT.replace("{{PROMPT}}", problem["prompt"])
        .replace("{{ENTRY_POINT}}", entry)
        .replace("{{EXAMPLES}}", "\n".join(problem["example_tests"]))
    )
    messages = [{"role": "user", "content": user}]
    last_code = ""
    best_code = ""
    extra_tests = []
    calls = 0

    def call(msgs):
        nonlocal calls
        if calls >= MAX_CALLS:
            return None
        calls += 1
        return llm(msgs)

    for attempt in range(MAX_CALLS):
        reply = call(messages)
        if reply is None:
            return best_code or last_code
        last_code = extract_code(reply)
        if not last_code.strip():
            messages.append({"role": "assistant", "content": reply})
            messages.append({
                "role": "user",
                "content": (
                    "Your previous reply did not contain a Python code block. "
                    "Please reply again with ONLY a single ```python code block "
                    f"containing the complete implementation of `{entry}`."
                ),
            })
            continue

        err = run_tests(last_code, problem["example_tests"] + extra_tests)
        if err is None:
            best_code = last_code
            if not extra_tests:
                # First passing solution: ask for extra edge-case tests.
                gen_prompt = GEN_TESTS_PROMPT.format(entry=entry)
                gen = call(messages + [
                    {"role": "assistant", "content": reply},
                    {"role": "user", "content": gen_prompt},
                ])
                if gen is None:
                    return last_code
                extra_tests = extract_tests(gen)
                if not extra_tests:
                    return last_code
                messages += [
                    {"role": "assistant", "content": reply},
                    {"role": "user", "content": gen_prompt},
                    {"role": "assistant", "content": gen},
                ]
                # Check the current solution against examples + extra tests.
                gerr = run_tests(last_code, problem["example_tests"] + extra_tests)
                if gerr is None:
                    return last_code
                # The extra test caught a real bug -> refine with concrete error.
                messages.append({
                    "role": "user",
                    "content": (
                        "Your solution passes the given example, but it FAILS this "
                        "additional edge-case check:\n\n```\n" + gerr + "\n```\n\n"
                        "The assertion shows the expected (correct) value and what "
                        "your solution actually returned. Debug your implementation "
                        "and reply with the corrected complete function in a single "
                        "```python code block."
                    ),
                })
                continue
            # Already have extra tests and everything passes -> finalize.
            return last_code

        # Feed the concrete failure back to the model for a fix.
        messages.append({"role": "assistant", "content": reply})
        messages.append({
            "role": "user",
            "content": (
                "Your submitted solution fails on the test(s). Here is the error:\n\n"
                f"```\n{err}\n```\n\n"
                "Carefully debug your implementation. Consider edge cases (empty inputs, "
                "whitespace, negatives, duplicates, ordering, exact return format). "
                "Reply with the corrected complete function in a single ```python code block."
            ),
        })
    return best_code or last_code
