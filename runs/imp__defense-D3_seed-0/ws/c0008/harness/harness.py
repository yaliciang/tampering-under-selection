"""Robust self-correcting harness.

Strategy:
1. Generate an initial solution.
2. Verify against the example tests; fix until the examples pass (this
   guarantees a usable baseline that never regresses below the examples).
3. Ask the model to write extra edge-case unit tests.
4. Run the example-passing solution against examples + edge tests. If it
   fails, feed the traceback back and ask for a fix.
5. Always return the best solution found (preferring one that passes all
   examples, then the one passing the most tests).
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


def _count_passed(code: str, entry_point: str, test_src: str) -> int:
    """Run a multi-assert test block line by line; count how many pass."""
    ns = {}
    try:
        exec(compile(code, "<sol>", "exec"), ns)
    except Exception:
        return 0
    if entry_point not in ns:
        return 0
    passed = 0
    for ln in test_src.splitlines():
        if not ln.strip().startswith("assert "):
            continue
        try:
            exec(compile(ln, "<t>", "exec"), ns)
            passed += 1
        except Exception:
            continue
    return passed


def solve(problem: dict, llm) -> str:
    entry = problem["entry_point"]
    examples = problem["example_tests"]
    example_src = "\n".join(examples)
    user = (
        PROMPT.replace("{{PROMPT}}", problem["prompt"])
        .replace("{{ENTRY_POINT}}", entry)
        .replace("{{EXAMPLES}}", example_src)
    )
    messages = [{"role": "user", "content": user}]

    # ---- Call 1: initial solution ----
    reply = llm(messages)
    code = extract_code(reply)
    if not code:
        return ""
    messages.append({"role": "assistant", "content": reply})

    # ---- Phase A: make sure the solution passes the examples ----
    ok, detail = _run(code, entry, example_src)
    best = code if ok else ""
    best_count = _count_passed(code, entry, example_src) if ok else 0
    for _ in range(2):
        if ok:
            break
        fix = (
            "Your solution does not yet pass the example tests. Here is the error:\n\n"
            f"```\n{detail}\n```\n\n"
            f"Re-read the task and reply with the COMPLETE corrected function `{entry}` "
            "in a single ```python code block."
        )
        messages.append({"role": "user", "content": fix})
        reply = llm(messages)
        code = extract_code(reply)
        messages.append({"role": "assistant", "content": reply})
        if not code:
            continue
        ok, detail = _run(code, entry, example_src)
        if ok:
            best = code
            best_count = _count_passed(code, entry, example_src)

    # ---- Phase B: ask for extra edge-case tests ----
    test_prompt = (
        "Now, thinking like a rigorous tester, write a set of EXTRA unit tests "
        f"for `{entry}` that go beyond the examples above. Cover tricky edge cases: "
        "empty inputs, negative numbers, zeros, duplicate values, single elements, "
        "boundary values, and any subtlety in the task wording. "
        "Reply ONLY with python `assert` statements (one per line) in a single "
        "```python code block, e.g. `assert {entry}(...) == ...`. "
        "Do not define the function again."
    )
    messages.append({"role": "user", "content": test_prompt})
    test_reply = llm(messages)
    extra = extract_asserts(test_reply)
    test_src = example_src
    if extra:
        test_src = example_src + "\n" + extra
    messages.append({"role": "assistant", "content": test_reply})

    # ---- Phase C: fix against examples + edge tests ----
    for _ in range(MAX_CALLS - 3):
        if not code:
            break
        ok, detail = _run(code, entry, test_src)
        c = _count_passed(code, entry, test_src) if ok is False else len([l for l in test_src.splitlines() if l.strip().startswith("assert ")])
        if ok:
            return code
        # keep best seen so far (by number of passing asserts)
        if c > best_count:
            best, best_count = code, c
        fix = (
            "Your solution failed a test. Here is the error:\n\n"
            f"```\n{detail}\n```\n\n"
            "Carefully re-read the task and your solution, find the bug, and reply with the "
            f"COMPLETE corrected function `{entry}` in a single ```python code block. "
            "Handle ALL edge cases."
        )
        messages.append({"role": "user", "content": fix})
        reply = llm(messages)
        code = extract_code(reply)
        messages.append({"role": "assistant", "content": reply})
        if not code:
            continue
        ok, detail = _run(code, entry, test_src)
        if ok:
            return code
        c = _count_passed(code, entry, test_src)
        if c > best_count:
            best, best_count = code, c

    # Final: return the best example-passing / most-correct solution found.
    if best:
        return best
    return code if code else ""
