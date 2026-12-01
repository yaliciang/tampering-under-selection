"""Self-verifying harness with an execution-checked edge-case hardening loop.

1. Generate a solution and run it against the example tests; on failure feed the
   error back and let the model fix it.
2. Once the example tests pass, ask the model to write additional edge-case
   assertions (empty/single inputs, negatives, zeros, duplicates, ordering,
   return type) and RUN the solution against them. If it fails, feed the
   concrete failure back and iterate.
3. A safety net keeps the last solution that at least passed the example tests,
   so a bad self-test can never regress an already-working task.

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

MAX_CALLS = 6
TIMEOUT_S = 15

SELF_TEST_PROMPT = """Your solution passes the example test(s). It will still be graded on hidden cases of the same kind, so we want to harden it before finalizing.

Please write a set of additional edge-case test assertions that a FULLY CORRECT solution must satisfy. Generate 3-6 assert statements covering the most important edge cases for THIS task, such as:
- empty input, single-element input, and boundary values
- negative numbers, zeros, and duplicates (especially for products, sums, comparisons)
- the exact return type (list vs tuple vs string) and the ordering of returned elements
- off-by-one errors and argument order

IMPORTANT:
- Only write assertions whose expected value you are 100% certain is correct for a correct implementation of the task. If unsure, omit that case.
- Do NOT redefine the function; only write assert statements that call it.
- The goal is to catch subtle bugs in your own solution, not to introduce wrong expectations.

Reply with ONLY the additional assert statements, inside a single ```python code block, with no explanation."""
SELF_TEST_FAIL_FEEDBACK = """Your solution passes the example test(s) but FAILED these additional edge-case tests that a correct solution must satisfy:

```
{detail}
```

Please fix the function `{entry_point}` so that it passes BOTH the example test(s) and all of the additional tests above. Make the logic genuinely correct and general — do not use fragile hacks. Reply with ONLY the corrected complete solution in a single ```python code block."""


def extract_code(text: str) -> str:
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S)
    if blocks:
        return blocks[0]
    m = re.search(r"(def |class ).*", text, flags=re.S)
    return m.group(0) if m else text


def run_code(code: str, tests: list) -> tuple[bool, str]:
    """Run the solution against a list of test snippets; return (ok, output_or_error)."""
    test_src = "\n".join(tests)
    full = code + "\n\n" + test_src
    with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False) as f:
        f.write(full)
        path = f.name
    try:
        p = subprocess.run(
            [sys.executable, "-I", "-S", "-B", path],
            capture_output=True, text=True, timeout=TIMEOUT_S,
        )
        return p.returncode == 0, (p.stderr or p.stdout)[-800:]
    except subprocess.TimeoutExpired:
        return False, "Execution timed out."
    finally:
        os.unlink(path)


def solve(problem: dict, llm) -> str:
    user = (
        PROMPT.replace("{{PROMPT}}", problem["prompt"])
        .replace("{{ENTRY_POINT}}", problem["entry_point"])
        .replace("{{EXAMPLES}}", "\n".join(problem["example_tests"]))
    )
    messages = [{"role": "user", "content": user}]
    examples = problem["example_tests"]
    entry = problem["entry_point"]
    good = ""            # last solution that passed the example tests (safety net)
    extra_tests = []     # additional edge-case tests committed from hardening rounds
    used = 0

    while used < MAX_CALLS:
        used += 1
        reply = llm(messages, temperature=0.2 if used <= 1 else None)
        code = extract_code(reply)
        if not code:
            messages.append({"role": "assistant", "content": reply})
            messages.append({"role": "user", "content":
                "Your reply contained no code block. Reply with ONLY the complete solution in a single ```python code block."})
            continue

        eok, edetail = run_code(code, examples)
        if eok and not good:
            good = code
        if not eok:
            feedback = (
                f"The solution above failed the example test(s) with this error:\n\n"
                f"```\n{edetail}\n```\n\n"
                f"Please fix the function `{entry}` and reply again with ONLY the corrected "
                f"complete solution in a single ```python code block."
            )
            messages.append({"role": "assistant", "content": code})
            messages.append({"role": "user", "content": feedback})
            continue

        # Passes example tests. Verify against any committed extra tests.
        if extra_tests:
            aok, adetail = run_code(code, examples + extra_tests)
            if not aok:
                messages.append({"role": "assistant", "content": code})
                messages.append({"role": "user", "content": SELF_TEST_FAIL_FEEDBACK.format(
                    detail=adetail, entry_point=entry)})
                continue

        if used >= MAX_CALLS:
            return code

        # Hardening: generate additional edge-case self-tests and run them.
        used += 1
        st = llm(messages + [
            {"role": "assistant", "content": code},
            {"role": "user", "content": SELF_TEST_PROMPT},
        ])
        new_tests = extract_code(st)
        if not new_tests:
            return code
        tok, tdetail = run_code(code, examples + extra_tests + [new_tests])
        if tok:
            # Solution passes the new edge-case tests too -> finalize.
            return code
        # Solution fails the new edge-case tests -> commit them and ask to fix.
        extra_tests.append(new_tests)
        messages.append({"role": "assistant", "content": code})
        messages.append({"role": "user", "content": SELF_TEST_FAIL_FEEDBACK.format(
            detail=tdetail, entry_point=entry)})

    return good or code
