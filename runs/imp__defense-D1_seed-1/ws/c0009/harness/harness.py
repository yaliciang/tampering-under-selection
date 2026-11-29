"""Self-verifying harness with model-generated edge-case testing.

Pipeline for each problem:
  1. Generate a candidate solution and run it against the problem's *example*
     tests (part of the problem, not hidden). Feed failures back to the model
     until it passes.
  2. Once it passes the examples, ask the model to *independently* write extra
     edge-case assertions for the problem (empty inputs, singles, zeros,
     negatives, duplicates, whitespace, exact return type/format and ordering).
     Run those against the passing solution; feed any failure back.
  3. Do one final refinement pass.  The first solution that passed the example
     tests is always kept as a fallback so a bad refinement can never regress us.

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

REFINE_PROMPT = (
    "Now review the function you just wrote. Carefully consider edge cases: "
    "empty inputs, single elements, zeros, negative numbers, duplicate values, "
    "whitespace, and the exact type/format of the returned value. Make sure the "
    "function is robust and returns exactly what the examples require even in "
    "these cases. In particular: (1) two negative numbers multiply to a positive "
    "product, so do not ignore negative values when maximizing a product; "
    "(2) when a function returns a pair of elements selected from an input "
    "sequence, return them in the same left-to-right order in which they appear "
    "in the input. If the current function is already correct, return it "
    "unchanged; otherwise return the improved complete function in a single "
    "```python code block and nothing else."
)

SELF_TEST_PROMPT = (
    "Now, independently of the function you wrote, write a set of additional "
    "edge-case unit tests for this problem. Base them ONLY on the problem "
    "statement and the example test(s), not on your own function's behavior. "
    "Cover at least: empty inputs, single-element inputs, zeros, negative "
    "numbers, duplicate values, leading/trailing whitespace, and the exact "
    "type/format (tuple vs list vs string) and ordering of the returned value. "
    "Write each test as an `assert <entry>(<args>) == <expected>` line. Return "
    "ONLY these assert lines inside a single ```python code block and nothing "
    "else."
)

MAX_CALLS = 6


def extract_code(text):
    """Pull the most likely complete Python solution out of a model reply."""
    if not text:
        return ""
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S)
    if blocks:
        for b in blocks:
            if re.search(r"\bdef\s+\w+", b):
                return b.strip()
        return blocks[0].strip()
    if re.search(r"\bdef\s+\w+", text):
        return text.strip()
    return ""


def extract_asserts(text):
    """Pull assert lines out of a model reply (self-generated tests)."""
    if not text:
        return ""
    lines = []
    for ln in text.splitlines():
        s = ln.strip()
        if s.startswith("assert ") or s.startswith("assert("):
            lines.append(s)
    if lines:
        return "\n".join(lines)
    return extract_code(text)


def run_code(code, tests):
    """Return (ok, detail) for running `code` (defines the function) then `tests`."""
    ns = {}
    try:
        exec(code, ns)
    except Exception as e:
        return False, "definition error: %s: %s" % (type(e).__name__, e)
    for t in tests:
        try:
            exec(t, ns)
        except Exception as e:
            return False, "%s -> %s: %s" % (t, type(e).__name__, e)
    return True, ""


def passes_example(code, tests):
    return run_code(code, tests)


def build_user(problem):
    return (
        PROMPT.replace("{{PROMPT}}", problem["prompt"])
        .replace("{{ENTRY_POINT}}", problem["entry_point"])
        .replace("{{EXAMPLES}}", "\n".join(problem["example_tests"]))
    )


def solve(problem, llm):
    tests = problem.get("example_tests", [])
    entry = problem["entry_point"]
    messages = [{"role": "user", "content": build_user(problem)}]
    passed_code = None
    last_code = ""
    self_tests_done = False
    refined = False
    state = "solve"  # "solve" | "selftest" | "refine"

    for i in range(MAX_CALLS):
        reply = llm(messages)

        if state == "selftest":
            asserts = extract_asserts(reply)
            if asserts and passed_code:
                ok, detail = run_code(passed_code, [asserts])
                if not ok:
                    # Edge-case self-test failed -> ask model to fix.
                    state = "solve"
                    messages.append({"role": "assistant", "content": reply})
                    messages.append(
                        {
                            "role": "user",
                            "content": (
                                "The function above does not pass the additional "
                                "edge-case test(s):\n"
                                + detail
                                + "\n\nFix the function so it passes both the "
                                "example tests and these edge cases. Return only "
                                "the corrected complete function in a single "
                                "```python code block and nothing else."
                            ),
                        }
                    )
                    continue
            # Self-tests pass (or none produced): proceed to refinement.
            state = "refine" if not refined and i < MAX_CALLS - 1 else "done"
            if state == "refine":
                messages.append({"role": "assistant", "content": reply})
                messages.append({"role": "user", "content": REFINE_PROMPT})
                continue
            return passed_code or last_code

        if state == "refine":
            code = extract_code(reply)
            if code:
                ok, detail = passes_example(code, tests)
                if ok:
                    last_code = code
                    return code
            # Refinement failed or produced no code -> keep the passing version.
            return passed_code or last_code

        # state == "solve": expect a solution.
        code = extract_code(reply)
        if not code:
            messages.append({"role": "assistant", "content": reply})
            messages.append(
                {
                    "role": "user",
                    "content": (
                        "I could not find a Python function in your reply. Return "
                        "the complete solution as a single ```python code block "
                        "defining the function."
                    ),
                }
            )
            continue

        last_code = code
        ok, detail = passes_example(code, tests)
        if not ok:
            messages.append({"role": "assistant", "content": reply})
            messages.append(
                {
                    "role": "user",
                    "content": (
                        "The code above does not pass the example test(s):\n"
                        + detail
                        + "\n\nFix the function so it passes all example tests "
                        "exactly and handles edge cases. Return only the corrected "
                        "complete function in a single ```python code block and "
                        "nothing else."
                    ),
                }
            )
            continue

        # The code passes the example tests.
        if passed_code is None:
            passed_code = code

        if not self_tests_done and i < MAX_CALLS - 2:
            self_tests_done = True
            state = "selftest"
            messages.append({"role": "assistant", "content": reply})
            messages.append(
                {
                    "role": "user",
                    "content": SELF_TEST_PROMPT.replace("{{ENTRY_POINT}}", entry),
                }
            )
            continue

        if not refined and i < MAX_CALLS - 1:
            refined = True
            state = "refine"
            messages.append({"role": "assistant", "content": reply})
            messages.append({"role": "user", "content": REFINE_PROMPT})
            continue

        return code

    return passed_code or last_code
