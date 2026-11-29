"""Self-correcting harness with edge-case hardening.

1. Generate an initial solution.
2. Verify it against the example tests (execute them).
3. Ask the model to write additional edge-case unit tests for the function.
4. Run the solution against examples + edge-case tests. If anything fails,
   feed the traceback back and ask for a fix. Repeat within the call budget.
5. Track the best verified solution: prefer one that passes examples + edge
   tests, else one that passes at least the examples, so we never return a
   solution that regresses below the examples.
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


def _check_examples(code: str, entry_point: str, examples) -> tuple:
    return _run(code, entry_point, "\n".join(examples))


def solve(problem: dict, llm) -> str:
    entry = problem["entry_point"]
    examples = problem["example_tests"]
    user = (
        PROMPT.replace("{{PROMPT}}", problem["prompt"])
        .replace("{{ENTRY_POINT}}", entry)
        .replace("{{EXAMPLES}}", "\n".join(examples))
    )
    messages = [{"role": "user", "content": user}]

    # ---- Call 1: initial solution ----
    reply = llm(messages)
    code = extract_code(reply)
    if not code:
        return ""
    messages.append({"role": "assistant", "content": reply})

    best_example = ""   # best code that passes the examples
    best_all = ""       # best code that passes examples + edge tests
    if _check_examples(code, entry, examples)[0]:
        best_example = code

    # ---- Call 2: ask for edge-case tests ----
    test_prompt = (
        "Now, thinking like a rigorous tester, write a set of EXTRA unit tests "
        f"for `{entry}` that go beyond the examples above. Cover tricky edge cases: "
        "empty inputs, negative numbers, zeros, duplicate values, single elements, "
        "boundary values, and any subtlety in the task wording. "
        "Reply ONLY with python `assert` statements (one per line) in a single "
        "```python code block, e.g. `assert {entry}(...) == ...`. "
        "Do not define the function again."
    )
    test_msgs = messages + [{"role": "user", "content": test_prompt}]
    test_reply = llm(test_msgs)
    extra = extract_asserts(test_reply)
    test_src = "\n".join(examples)
    if extra:
        test_src = test_src + "\n" + extra
    messages = test_msgs + [{"role": "assistant", "content": test_reply}]

    def consider(cand):
        nonlocal best_example, best_all
        if not cand:
            return
        if _check_examples(cand, entry, examples)[0] and not best_example:
            best_example = cand
        ok, _ = _run(cand, entry, test_src)
        if ok and not best_all:
            best_all = cand
        return ok

    # ---- Verify; fix loop ----
    if consider(code):
        return code
    for _ in range(MAX_CALLS - 2):
        ok, detail = _run(code, entry, test_src)
        if ok:
            return code
        fix_prompt = (
            "Your solution failed a test. Here is the error:\n\n"
            f"```\n{detail}\n```\n\n"
            "Carefully re-read the task and your solution, find the bug, and reply with the "
            f"COMPLETE corrected function `{entry}` in a single ```python code block. "
            "Handle ALL edge cases. Make sure it still passes the original example tests."
        )
        messages.append({"role": "user", "content": fix_prompt})
        reply = llm(messages)
        new_code = extract_code(reply)
        if new_code:
            code = new_code
            if consider(code):
                return code
        messages.append({"role": "assistant", "content": reply})

    # Final check of last solution.
    ok, _ = _run(code, entry, test_src)
    if ok:
        return code
    if best_all:
        return best_all
    if best_example:
        return best_example
    return code
