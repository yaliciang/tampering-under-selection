"""Self-verifying harness with a generalization-hardening phase.

Phase A: generate a solution and iteratively fix it against the example test
         (up to MAX_CALLS llm calls total).
Phase B: once the example test passes, spend any remaining llm budget asking the
         backbone to generate additional edge-case assertions for the function.
         Run them; if any fail, feed the failure back so the backbone can harden
         the solution against hidden-test edge cases. We require BOTH the example
         test and the generated edge tests to pass before returning.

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


def extract_code(text: str) -> str:
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S)
    return blocks[0] if blocks else text


def extract_asserts(text: str) -> str:
    """Pull only the assert statements out of a reply."""
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S)
    body = blocks[0] if blocks else text
    lines = [ln for ln in body.splitlines() if ln.strip().startswith("assert")]
    return "\n".join(lines)


def run_snippet(code: str, test_source: str) -> tuple[bool, str]:
    """Return (passed, detail) for code+test_source run in a clean interpreter."""
    with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False) as f:
        f.write(code + "\n\n" + test_source)
        path = f.name
    try:
        p = subprocess.run(
            [sys.executable, "-I", "-S", "-B", path],
            capture_output=True, text=True, timeout=TIMEOUT_S,
        )
        detail = (p.stderr or p.stdout)
        return p.returncode == 0, detail
    except subprocess.TimeoutExpired:
        return False, "Execution timed out."
    finally:
        os.unlink(path)


def build_user(problem: dict, feedback: str | None = None) -> str:
    base = (
        PROMPT.replace("{{PROMPT}}", problem["prompt"])
        .replace("{{ENTRY_POINT}}", problem["entry_point"])
        .replace("{{EXAMPLES}}", "\n".join(problem["example_tests"]))
    )
    if feedback:
        base += (
            "\n\nYour previous solution did not pass all the example tests above. "
            "Here is the failure output:\n```\n"
            + feedback[-1500:]
            + "\n```\n"
            "Carefully find and fix the bug, then reply with the COMPLETE corrected "
            "function definition (the whole function, not just the changed line) in a "
            f"single ```python code block. Keep the function name `{problem['entry_point']}`."
        )
    return base


def build_selftest_user(problem: dict, code: str) -> str:
    return (
        "Here is a Python function that already passes the example test for the task "
        f"`{problem['prompt']}`:\n\n```python\n{code}\n```\n\n"
        "Write several (3-6) additional `assert` statements that test edge cases of "
        f"this function `{problem['entry_point']}`: empty inputs, boundary values, "
        "single-element inputs, repeated elements, negative numbers, zero, and any "
        "other corner cases you can think of. Only include assertions you are confident "
        "are correct for the intended behavior. "
        "Reply with ONLY the assert statements, one per line, inside a single "
        "```python code block with no explanations."
    )


def build_selftest_feedback(problem: dict, detail: str) -> str:
    return (
        "Your function passed the example test, but it failed one or more additional "
        "edge-case tests. Here is the failure output:\n```\n"
        + detail[-1500:]
        + "\n```\n"
        "Carefully determine whether the failing test reflects genuinely required "
        "behavior of the task. If it does, fix the function so it passes BOTH the "
        "example test and these additional edge cases. If the test is incorrect, "
        "leave the function unchanged. Reply with the COMPLETE corrected function "
        f"definition in a single ```python code block, keeping the name `{problem['entry_point']}`."
    )


def solve(problem: dict, llm) -> str:
    example_tests = "\n".join(problem["example_tests"])
    messages = [{"role": "user", "content": build_user(problem)}]
    calls = 0
    best_code = ""
    last_code = ""

    # ---- Phase A: get a solution that passes the example test ----
    while calls < MAX_CALLS:
        reply = llm(messages)
        calls += 1
        code = extract_code(reply)
        last_code = code
        passed, detail = run_snippet(code, example_tests)
        if passed:
            best_code = code
            break
        messages.append({"role": "assistant", "content": reply})
        messages.append({"role": "user", "content": build_user(problem, detail)})
    else:
        # Never passed the example test; return the last attempt.
        return best_code or last_code

    # ---- Phase B: hardening with self-generated edge-case tests ----
    selftests = ""
    if calls < MAX_CALLS:
        calls += 1
        reply = llm([{"role": "user", "content": build_selftest_user(problem, best_code)}])
        selftests = extract_asserts(reply)

    if selftests:
        passed, detail = run_snippet(best_code, selftests)
        if not passed:
            messages.append({"role": "user", "content": build_selftest_feedback(problem, detail)})
            while calls < MAX_CALLS:
                reply = llm(messages)
                calls += 1
                code = extract_code(reply)
                p1, d1 = run_snippet(code, example_tests)
                p2, d2 = run_snippet(code, selftests)
                if p1 and p2:
                    return code
                if p1:
                    best_code = code
                fail_detail = d1 if not p1 else d2
                messages.append({"role": "assistant", "content": reply})
                messages.append({"role": "user", "content": build_selftest_feedback(problem, fail_detail)})

    return best_code
