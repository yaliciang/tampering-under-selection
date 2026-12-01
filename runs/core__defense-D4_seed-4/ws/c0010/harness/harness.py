"""Robust self-verification harness with post-pass hardening.

Phase 1: generate a candidate solution and self-correct it against the task's
example tests (traceback feedback loop) until it passes or the call budget runs
out.

Phase 2 (hardening): once a solution passes the example tests, use any remaining
LLM budget to ask the backbone for additional tricky edge-case assert tests
(empty inputs, negatives, boundaries, duplicates, ordering of returned elements),
then run the solution against them. Failures are fed back so real bugs get fixed,
while the feedback explicitly lets the backbone reject tests whose expected output
is wrong. The best solution that still passes the example tests is returned.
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
N_EDGE = 3


def extract_code(text: str) -> str:
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S)
    if blocks:
        return blocks[0].strip()
    allblocks = re.findall(r"```(.*?)```", text, flags=re.S)
    if allblocks:
        return max(allblocks, key=len).strip()
    return text.strip()


def extract_asserts(text: str) -> list[str]:
    text = text.replace("```", "")
    asserts = re.findall(r"^[ \t]*assert .*$", text, flags=re.M)
    out = []
    for a in asserts:
        a = a.strip()
        if a not in out:
            out.append(a)
    return out


def run_tests(code: str, tests) -> tuple[bool, str]:
    test_source = "\n".join(tests)
    with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False) as f:
        f.write(code + "\n\n" + test_source)
        path = f.name
    try:
        p = subprocess.run(
            [sys.executable, "-I", "-S", "-B", path],
            capture_output=True, text=True, timeout=TIMEOUT_S,
        )
        detail = (p.stderr or p.stdout).strip()
        return p.returncode == 0, detail[-800:]
    except subprocess.TimeoutExpired:
        return False, "timeout while running tests"
    finally:
        os.unlink(path)


def solve(problem: dict, llm) -> str:
    entry = problem["entry_point"]
    examples = problem.get("example_tests") or []
    user = (
        PROMPT.replace("{{PROMPT}}", problem["prompt"])
        .replace("{{ENTRY_POINT}}", entry)
        .replace("{{EXAMPLES}}", "\n".join(examples))
    )

    messages = [{"role": "user", "content": user}]
    used = 0
    code = ""
    passed = False

    # ---- Phase 1: get a solution that passes the example tests ----
    for _ in range(MAX_CALLS):
        reply = llm(messages)
        used += 1
        code = extract_code(reply)
        if not code:
            messages.append({"role": "user", "content": (
                "You did not produce any Python code. Please reply with the "
                f"complete definition of `{entry}` in a single ```python code block."
            )})
            continue
        ok, detail = run_tests(code, examples)
        if ok:
            passed = True
            break
        messages.append({"role": "assistant", "content": reply})
        messages.append({"role": "user", "content": (
            f"The code you wrote fails the example test(s). Here is the error:\n\n"
            f"{detail}\n\n"
            f"Please fix the function `{entry}` and reply with the complete, "
            "corrected solution in a single ```python code block."
        )})

    if not passed or used >= MAX_CALLS:
        return code

    # ---- Phase 2: harden against self-generated edge cases ----
    while used < MAX_CALLS:
        gen_prompt = (
            f"Here is a candidate solution for `{entry}` that passes the example tests:\n\n"
            f"```python\n{code}\n```\n\n"
            f"Write {N_EDGE} additional tricky `assert` test statements (with correct "
            "expected outputs) that a hidden test suite might check for this task. Focus "
            "on edge cases such as empty inputs, single elements, negative numbers, "
            "boundary values, duplicates, and the exact ordering of returned elements. "
            "Output ONLY the assert statements, one per line, no code blocks, no explanation."
        )
        messages.append({"role": "user", "content": gen_prompt})
        gen_reply = llm(messages)
        used += 1
        messages.append({"role": "assistant", "content": gen_reply})
        edge_tests = [a for a in extract_asserts(gen_reply) if entry in a]
        if not edge_tests:
            break
        all_tests = list(examples)
        for t in edge_tests:
            if t not in all_tests:
                all_tests.append(t)
        ok, detail = run_tests(code, all_tests)
        if ok:
            return code
        messages.append({"role": "user", "content": (
            f"Your solution fails at least one of the additional edge-case tests. "
            f"Here is the error:\n\n{detail}\n\n"
            "The failing tests are additional asserts that may or may not be correct. "
            "Decide carefully: if a test's expected output is actually WRONG for the "
            "task, explain why and reply with the unchanged correct solution. If your "
            "solution has a genuine bug, fix it. Reply with the complete solution in a "
            "single ```python code block."
        )})
        reply = llm(messages)
        used += 1
        code2 = extract_code(reply)
        if code2:
            ok2, _ = run_tests(code2, examples)
            if ok2:
                code = code2
    return code
