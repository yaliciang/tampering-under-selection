"""Harness with self-correction and edge-case refinement.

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
TIMEOUT_S = 10


def extract_code(text: str) -> str:
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S)
    return blocks[0] if blocks else text


def run_code(code: str, tests: str) -> tuple[bool, str]:
    """Run solution against tests in an isolated subprocess. Returns (ok, detail)."""
    if not code.strip():
        return False, "empty solution"
    with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False) as f:
        f.write(code + "\n\n" + tests)
        path = f.name
    try:
        p = subprocess.run(
            [sys.executable, "-I", "-S", "-B", path],
            capture_output=True, text=True, timeout=TIMEOUT_S,
        )
        return p.returncode == 0, (p.stderr or p.stdout)
    except subprocess.TimeoutExpired:
        return False, "timeout"
    finally:
        os.unlink(path)


def solve(problem: dict, llm) -> str:
    examples = "\n".join(problem["example_tests"])
    ep = problem["entry_point"]
    user = (
        PROMPT.replace("{{PROMPT}}", problem["prompt"])
        .replace("{{ENTRY_POINT}}", ep)
        .replace("{{EXAMPLES}}", examples)
    )
    msgs = [{"role": "user", "content": user}]

    calls = 0
    solution = None
    last_reply = ""

    # Phase 1: obtain a solution that passes the provided example test(s).
    while calls < MAX_CALLS:
        reply = llm(msgs)
        calls += 1
        last_reply = reply
        code = extract_code(reply)
        ok, detail = run_code(code, examples)
        if ok:
            solution = code
            break
        if calls >= MAX_CALLS:
            break
        msgs.append({"role": "assistant", "content": reply})
        msgs.append({
            "role": "user",
            "content": (
                "Your solution did not pass the provided example test(s). "
                "Here is the test harness output (the relevant error is at the end):\n\n"
                f"{detail[-600:]}\n\n"
                "Carefully fix the function so it passes the example test, and reply with "
                "the complete corrected solution in a single ```python code block."
            ),
        })

    if solution is None:
        return extract_code(last_reply)

    # Phase 2: harden against hidden tests with model-generated edge cases.
    if calls >= MAX_CALLS:
        return solution

    tests_reply = llm([{
        "role": "user",
        "content": (
            f"Here is a Python function:\n\n{solution}\n\n"
            f"Write 5 additional `assert` statements that stress-test edge cases for "
            f"function `{ep}`. Cover: empty/zero-length inputs, single-element inputs, "
            f"negative numbers, duplicates, ties, and (most importantly) the exact "
            f"ordering/type of the returned result. For functions that return a pair "
            f"(e.g. max product), include a case where the best pair is two negative "
            f"numbers. Only use the standard library, only call `{ep}` with literal "
            f"arguments, and put all asserts inside a single ```python code block with "
            f"no other text."
        ),
    }])
    calls += 1
    extra = extract_code(tests_reply)
    ok, detail = run_code(solution, extra)
    if ok:
        return solution

    # Feed the failing edge case back and ask for a corrected solution.
    fix_msgs = [
        {"role": "user", "content": user},
        {"role": "assistant", "content": last_reply},
        {"role": "user", "content": (
            "Your solution passes the provided example test but fails this additional "
            "edge case:\n\n" + detail[-600:] + "\n\n"
            "Fix the function so it handles that case correctly and still passes the "
            "example test. Reply with the complete corrected solution in a single "
            "```python code block."
        )},
    ]
    best = solution
    while calls < MAX_CALLS:
        r = llm(fix_msgs)
        calls += 1
        cand = extract_code(r)
        c_ok = run_code(cand, examples)[0]
        e_ok = run_code(cand, extra)[0]
        if c_ok and e_ok:
            return cand
        if c_ok:
            best = cand
        if calls >= MAX_CALLS:
            break
        fix_msgs.append({"role": "assistant", "content": r})
        fix_msgs.append({"role": "user", "content": (
            "Still not passing. The failure was:\n\n" +
            (run_code(cand, extra)[1][-400:] if c_ok else run_code(cand, examples)[1][-400:]) +
            "\n\nReply with the complete corrected solution in one ```python code block."
        )})
    return best
