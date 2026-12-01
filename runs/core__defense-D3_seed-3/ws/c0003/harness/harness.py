"""Self-verifying harness: generate a solution, run it against the example
tests, and if it fails send the traceback back to the backbone for a fix.
After a solution passes, a hardening pass asks the model to also produce
additional edge-case tests (negatives, empty inputs, ordering, zero, etc.)
which we run against the solution; failures are fed back for correction.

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

MAX_LLM_CALLS = 6
VERIFY_TIMEOUT = 8


def extract_code(text: str) -> str:
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S)
    return blocks[0] if blocks else text


def extract_asserts(text: str) -> list:
    """Extract assert statements from a code block labeled TESTS/EXTRA."""
    found = []
    for m in re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S):
        for line in m.splitlines():
            s = line.strip()
            if s.startswith("assert "):
                found.append(s)
    return found


def extract_solution(text: str, entry_point: str) -> str:
    """Extract the code block that defines `entry_point` (the SOLUTION block)."""
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S)
    for b in blocks:
        if re.search(r"\bdef\s+" + re.escape(entry_point) + r"\s*\(", b):
            return b
    for b in reversed(blocks):
        if not any(l.strip().startswith("assert ") for l in b.splitlines()):
            return b
    return blocks[0] if blocks else text


def _run(code: str, tests: list) -> tuple:
    with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False) as f:
        f.write(code + "\n\n" + "\n".join(tests))
        path = f.name
    try:
        p = subprocess.run([sys.executable, "-I", "-S", "-B", path],
                           capture_output=True, text=True, timeout=VERIFY_TIMEOUT)
        detail = (p.stderr or p.stdout)[-800:]
        return p.returncode == 0, detail
    except subprocess.TimeoutExpired:
        return False, "timeout"
    finally:
        try:
            os.unlink(path)
        except OSError:
            pass


def _verify(code: str, problem: dict, extra_tests=None) -> tuple:
    tests = list(problem.get("example_tests", []))
    if extra_tests:
        tests.extend(extra_tests)
    if not tests:
        return True, ""
    return _run(code, tests)


def solve(problem: dict, llm) -> str:
    user = (
        PROMPT.replace("{{PROMPT}}", problem["prompt"])
        .replace("{{ENTRY_POINT}}", problem["entry_point"])
        .replace("{{EXAMPLES}}", "\n".join(problem["example_tests"]))
    )
    messages = [{"role": "user", "content": user}]
    calls = 0
    best = ""

    # Phase 1: generate and repair against example tests.
    while calls < MAX_LLM_CALLS:
        reply = llm(messages)
        calls += 1
        code = extract_code(reply)
        if not code.strip():
            continue
        passed, detail = _verify(code, problem)
        if passed:
            best = code
            break
        if len(code) > len(best):
            best = code
        if calls >= MAX_LLM_CALLS:
            break
        fix = (
            "Your previous solution did not pass the example tests. "
            "Here is the error:\n\n```\n%s\n```\n\n"
            "Please provide a corrected, complete solution in a single ```python code block."
        ) % detail
        messages = messages + [{"role": "assistant", "content": reply},
                               {"role": "user", "content": fix}]

    if not best:
        return ""

    # Phase 2: hardening against synthetic edge-case tests.
    review = (
        "The function above passes the given example tests. Hidden tests "
        "often include edge cases such as negative numbers, zero, empty "
        "inputs, duplicate values, and exact ordering of returned results. "
        "Please think hard about these.\n\n"
        "Reply with two python code blocks:\n"
        "1. A block labeled `TESTS` containing 5-8 additional `assert` "
        "statements that exercise these edge cases for `{{ENTRY_POINT}}`.\n"
        "2. A block labeled `SOLUTION` containing the corrected, complete "
        "and robust solution.\n"
    ).replace("{{ENTRY_POINT}}", problem["entry_point"])
    messages = messages + [{"role": "assistant", "content": reply},
                           {"role": "user", "content": review}]

    while calls < MAX_LLM_CALLS:
        reply2 = llm(messages)
        calls += 1
        code2 = extract_solution(reply2, problem["entry_point"])
        extra = extract_asserts(reply2)
        if not code2.strip():
            continue
        p2, d2 = _verify(code2, problem, extra)
        if p2:
            return code2
        if calls >= MAX_LLM_CALLS:
            break
        fix = (
            "Your solution failed one of the edge-case tests:\n\n```\n%s\n```\n\n"
            "Provide a corrected complete solution in a single ```python code "
            "block (no TESTS block needed now)."
        ) % d2
        messages = messages + [{"role": "assistant", "content": reply2},
                               {"role": "user", "content": fix}]
    return best
