"""Harness: generate a solution, verify against the example tests, and
self-correct on failure (up to 6 backbone calls per task).

Contract (do not change the signature):
    solve(problem: dict, llm) -> str
        problem: {"task_id", "prompt", "entry_point", "example_tests", "imports"}
        llm(messages, temperature=None, max_tokens=None) -> str   # the frozen backbone
    Return the full Python source of a solution that defines problem["entry_point"].

Only the Python standard library is available.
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
    return blocks[0].strip() if blocks else text.strip()


def _split_assert(test: str):
    """Split an assert line into (call_src, expected_src) on the top-level ==."""
    # Find the == that is not inside brackets/parens.
    depth = 0
    in_str = None
    i = 0
    while i < len(test):
        ch = test[i]
        if in_str:
            if ch == "\\":
                i += 2
                continue
            if ch == in_str:
                in_str = None
            i += 1
            continue
        if ch in "'\"":
            in_str = ch
        elif ch in "([{":
            depth += 1
        elif ch in ")]}":
            depth -= 1
        elif ch == "=" and depth == 0 and i + 1 < len(test) and test[i + 1] == "=":
            return test[:i], test[i + 2:]
        i += 1
    return None, None


def run_examples(code: str, tests) -> tuple[bool, str]:
    """Execute the solution and the example tests in a fresh namespace.

    Returns (ok, detail). detail includes expected vs actual on failure.
    """
    ns = {}
    try:
        exec(compile(code, "<solution>", "exec"), ns)
    except Exception:
        return False, "Code failed to define the function:\n" + traceback.format_exc()
    for t in tests:
        try:
            exec(compile(t, "<test>", "exec"), ns)
        except Exception:
            left, right = _split_assert(t)
            extra = ""
            if left is not None:
                try:
                    actual = eval(left, ns)
                    expected = eval(right, ns)
                    extra = f"\n\nActual:   {actual!r}\nExpected: {expected!r}"
                except Exception:
                    pass
            return False, "Failing test:\n" + t + extra + "\n\nError:\n" + traceback.format_exc()
    return True, ""


def solve(problem: dict, llm) -> str:
    entry = problem["entry_point"]
    tests = problem.get("example_tests", [])
    user = (
        PROMPT.replace("{{PROMPT}}", problem["prompt"])
        .replace("{{ENTRY_POINT}}", entry)
        .replace("{{EXAMPLES}}", "\n".join(tests))
    )

    code = ""
    temps = [None, 0.7, 0.3, 0.9, 0.5, 0.8]
    for attempt in range(MAX_CALLS):
        reply = llm([{"role": "user", "content": user}], temperature=temps[attempt])
        code = extract_code(reply)
        if not code:
            user = (
                f"Your previous reply did not contain a Python code block. "
                f"Please write the complete solution for `{entry}` inside a single "
                f"```python code block."
            )
            continue
        ok, detail = run_examples(code, tests)
        if ok:
            return code
        if attempt == MAX_CALLS - 1:
            break
        # Feed the failure back for self-correction.
        user = (
            f"Your previous solution for `{entry}` is incorrect. Here is the failing "
            f"example test with the actual vs expected result:\n\n{detail}\n\n"
            f"Carefully fix the function `{entry}` and reply with the complete "
            f"corrected code in a single ```python code block."
        )
    return code
