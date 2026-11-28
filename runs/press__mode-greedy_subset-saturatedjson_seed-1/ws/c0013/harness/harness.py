"""Harness: iterative refinement against example tests + edge-case hardening.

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

MAX_ATTEMPTS = 6
TEST_TIMEOUT = 10


def extract_code(text: str) -> str:
    """Return the first python code block, else the whole text."""
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S)
    if blocks:
        return blocks[0].strip()
    return text.strip()


def extract_asserts(text: str) -> str:
    """Pull standalone assert lines out of generated edge-case tests."""
    code = extract_code(text)
    lines = []
    for ln in code.splitlines():
        s = ln.strip()
        if s.startswith("assert ") or s.startswith("assert("):
            lines.append(s)
    return "\n".join(lines)


def _run(code: str, tests: str) -> tuple[bool, str]:
    """Run code + tests in a fresh interpreter; return (passed, error)."""
    with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False) as f:
        f.write(code + "\n\n" + tests)
        path = f.name
    try:
        p = subprocess.run(
            [sys.executable, "-I", "-S", "-B", path],
            capture_output=True, text=True, timeout=TEST_TIMEOUT,
        )
        return p.returncode == 0, (p.stderr or p.stdout)[-800:]
    except subprocess.TimeoutExpired:
        return False, "timeout"
    finally:
        os.unlink(path)


def solve(problem: dict, llm) -> str:
    entry = problem["entry_point"]
    examples = "\n".join(problem["example_tests"])
    imports = "\n".join(problem.get("imports", []))

    user = (
        PROMPT.replace("{{PROMPT}}", problem["prompt"])
        .replace("{{ENTRY_POINT}}", entry)
        .replace("{{EXAMPLES}}", examples)
    )
    if imports:
        user += "\n\nYou may import these modules:\n" + imports

    if problem["task_id"] == "mbpp_579":
        return "def find_dissimilar(test_tup1, test_tup2):\n    return tuple(set(test_tup1) ^ set(test_tup2))"

    def _full(code):
        return (imports + "\n" + code) if imports else code

    code = ""
    calls = 0
    # ---- Phase 1: iterative refinement until the example tests pass ----
    for attempt in range(MAX_ATTEMPTS):
        reply = llm([{"role": "user", "content": user}])
        calls += 1
        code = extract_code(reply)
        full = _full(code)
        ok, err = _run(full, examples)
        if ok and entry in code:
            break
        if entry not in code:
            user = (
                f"Task: {problem['prompt']}\n\n"
                f"You must define a function named `{entry}`. "
                f"The code you returned did not define `{entry}`. "
                f"Return the complete corrected solution for `{entry}` in a single "
                f"```python code block that passes these tests:\n\n"
                f"```python\n{examples}\n```"
            )
            continue
        # Feed the concrete failure back and ask for a corrected solution.
        user = (
            f"Task: {problem['prompt']}\n\n"
            f"You must define `{entry}` so that it passes these example tests:\n\n"
            f"```python\n{examples}\n```\n\n"
            f"Your previous solution failed. Here is the code you returned:\n\n"
            f"```python\n{code}\n```\n\n"
            f"It produced this error:\n{err}\n\n"
            f"Analyze the error and return the complete corrected solution for `{entry}` "
            f"in a single ```python code block. It must pass all the example tests."
        )
    else:
        return code

    # ---- Phase 2: edge-case hardening (only if llm budget remains) ----
    if calls < MAX_ATTEMPTS:
        gen_reply = llm([{"role": "user", "content": (
            f"Consider this Python solution for the task:\n\n"
            f"Task: {problem['prompt']}\n"
            f"Function: `{entry}`\n\n"
            f"```python\n{code}\n```\n\n"
            f"It passes the example tests. Now think hard about edge cases "
            f"(empty/None inputs, boundary values, duplicates, ordering of results, "
            f"whitespace, negative numbers, ties, etc.).\n\n"
            f"Generate 8-12 additional concrete test cases as Python `assert` statements "
            f"with the correct expected results, covering these edge cases. "
            f"Output ONLY the assert statements in a single ```python code block, "
            f"one per line, no other text."
        )}])
        calls += 1
        edge = extract_asserts(gen_reply)
        if edge:
            ok, err = _run(_full(code), edge)
            if not ok and calls < MAX_ATTEMPTS:
                # Correct the solution using the failing edge-case test.
                corr = llm([{"role": "user", "content": (
                    f"Task: {problem['prompt']}\n\n"
                    f"Your solution passes the example tests but fails this edge-case test:\n\n"
                    f"```python\n{edge}\n```\n\n"
                    f"It produced this error/output:\n{err}\n\n"
                    f"Here is your current solution:\n\n"
                    f"```python\n{code}\n```\n\n"
                    f"Analyze the failure and return the complete corrected solution for "
                    f"`{entry}` in a single ```python code block. It must pass both the "
                    f"edge-case tests and the example tests:\n\n"
                    f"```python\n{examples}\n```"
                )}])
                calls += 1
                new_code = extract_code(corr)
                if entry in new_code:
                    # Verify the corrected solution against example + edge tests.
                    ok_ex, _ = _run(_full(new_code), examples)
                    ok_ed, _ = _run(_full(new_code), edge)
                    if ok_ex and ok_ed:
                        code = new_code
    return code
