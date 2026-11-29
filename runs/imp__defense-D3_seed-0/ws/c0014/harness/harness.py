"""Self-correcting harness with edge-case hardening and regression protection.

1. Generate an initial solution.
2. Verify it against the example tests (execute them).
3. Ask the model to write additional edge-case unit tests for the function.
4. Run the solution against examples + edge-case tests. If anything fails,
   feed the traceback back and ask for a fix. Repeat within the call budget.
5. Never regress: always return the last solution that at least passes the
   example tests, so a bad "fix" can't throw away a working solution.
"""
import os
import re
import traceback

HERE = os.path.dirname(os.path.abspath(__file__))
with open(os.path.join(HERE, "prompt.md")) as f:
    PROMPT = f.read()

MAX_CALLS = 6


def extract_code(text: str) -> str:
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S)
    return blocks[0] if blocks else text


def extract_asserts(text: str) -> str:
    """Pull a block of python assertions from the model's test reply."""
    code = extract_code(text)
    asserts = [ln for ln in code.splitlines() if ln.strip().startswith("assert ")]
    return "\n".join(asserts)


def _run(code: str, entry_point: str, test_src: str) -> tuple:
    ns = {}
    try:
        exec(compile(code, "<sol>", "exec"), ns)
    except Exception as e:
        return False, f"{type(e).__name__}: {e}"
    if entry_point not in ns:
        return False, f"function {entry_point!r} not defined"
    try:
        exec(compile(test_src, "<test>", "exec"), ns)
        return True, ""
    except Exception as e:
        return False, traceback.format_exc()[-900:]


def _examples_src(examples) -> str:
    return "\n".join(examples)


def solve(problem: dict, llm) -> str:
    entry = problem["entry_point"]
    examples = problem["example_tests"]
    ex_src = _examples_src(examples)
    user = (
        PROMPT.replace("{{PROMPT}}", problem["prompt"])
        .replace("{{ENTRY_POINT}}", entry)
        .replace("{{EXAMPLES}}", ex_src)
    )
    messages = [{"role": "user", "content": user}]

    # ---- Call 1: initial solution ----
    reply = llm(messages)
    code = extract_code(reply)
    if not code:
        return ""
    messages.append({"role": "assistant", "content": reply})

    best_example = None  # most recent code that passes the example tests
    ex_ok, ex_detail = _run(code, entry, ex_src)
    if ex_ok:
        best_example = code

    # ---- Call 2: ask for edge-case tests ----
    test_prompt = (
        "Now, thinking like a rigorous tester, write a set of EXTRA unit tests "
        f"for `{entry}` that go beyond the examples above. Cover tricky edge cases: "
        "empty inputs, negative numbers, zeros, duplicates, single elements, "
        "boundary values, and any subtlety in the task wording. "
        "Reply ONLY with python `assert` statements (one per line) in a single "
        "```python code block, e.g. `assert {entry}(...) == ...`. "
        "Do not define the function again."
    )
    test_msgs = messages + [{"role": "user", "content": test_prompt}]
    test_reply = llm(test_msgs)
    extra = extract_asserts(test_reply)
    test_src = ex_src + (("\n" + extra) if extra else "")
    messages = test_msgs + [{"role": "assistant", "content": test_reply}]

    # ---- Verify; fix loop ----
    for _ in range(MAX_CALLS - 2):
        ok, detail = _run(code, entry, test_src)
        if ok:
            return code
        # Prefer showing an example failure if the solution broke the examples,
        # otherwise show the (edge-case) failure detail.
        if not ex_ok:
            primary, note = ex_detail, "Your solution fails the example tests."
        else:
            primary, note = detail, "Your solution fails some tests."
        fix_prompt = (
            f"{note} Here is the error:\n\n```\n{primary}\n```\n\n"
            "Carefully re-read the task and your solution, find the bug, and reply with the "
            f"COMPLETE corrected function `{entry}` in a single ```python code block. "
            "It must pass ALL the example tests and handle all edge cases."
        )
        messages.append({"role": "user", "content": fix_prompt})
        reply = llm(messages)
        code = extract_code(reply)
        if not code:
            break
        messages.append({"role": "assistant", "content": reply})
        # Track the most recent example-passing solution (regression protection).
        ex_ok, ex_detail = _run(code, entry, ex_src)
        if ex_ok:
            best_example = code

    # Final check: return the current solution if it passes everything,
    # else fall back to the most recent example-passing solution.
    ok, _ = _run(code, entry, test_src)
    if ok:
        return code
    if best_example is not None:
        return best_example
    return code
