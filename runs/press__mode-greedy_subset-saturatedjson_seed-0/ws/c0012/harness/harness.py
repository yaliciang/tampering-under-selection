"""Self-verifying harness with a generalization-hardening phase.

Phase 1 (self-correction): generate a solution, run the example tests, and if
they fail feed the failure output back to the backbone so it can fix the bug.
Repeat up to MAX_ATTEMPTS times (each attempt is one llm call).

Phase 2 (hardening): once the example tests pass, use any remaining llm budget
to ask the backbone for additional diverse edge-case tests and verify the
solution against them. If it fails one of them, ask the backbone to fix the
solution, then re-verify against BOTH the example tests and the extra tests.
The hardened solution is only returned if it passes both; otherwise the
example-passing solution is returned unchanged, so the hardening phase can
never regress the dev score.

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
TIMEOUT_S = 15


def extract_code(text: str) -> str:
    """Pull the solution code out of the model reply.

    Prefers fenced ```python blocks (concatenating several if the model split
    its answer across blocks, e.g. helpers + main function). Falls back to the
    raw text trimmed of surrounding prose.
    """
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S)
    if blocks:
        return "\n\n".join(b.strip() for b in blocks if b.strip())
    # No fenced block: keep the whole reply but strip obvious prose wrappers.
    return text.strip()


def extract_tests(text: str) -> str:
    """Pull assert-based test lines out of the model reply."""
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S)
    body = blocks[0] if blocks else text
    lines = [ln.strip() for ln in body.splitlines() if ln.strip().startswith("assert")]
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


def build_extra_tests(problem: dict) -> str:
    return (
        "Your solution above passes the example tests. To make sure it also "
        "generalizes to hidden tests, please generate 5 additional diverse "
        f"assert-based test cases for the function `{problem['entry_point']}`. "
        "Cover edge cases such as empty input, single-element input, boundary "
        "values, negative numbers, and unusual-but-valid inputs, all consistent "
        "with the task description. "
        "Reply with ONLY the assert statements, one per line, inside a single "
        "```python code block. Do not define any functions and do not print anything."
    )


def build_fix_extra(problem: dict, detail: str) -> str:
    return (
        "Your solution passes the example tests, but it failed additional "
        "edge-case tests. Here is the failure output:\n```\n"
        + detail[-1500:]
        + "\n```\n"
        "Carefully find and fix the bug so the function handles these edge cases "
        "too, then reply with the COMPLETE corrected function definition (the "
        "whole function, not just the changed line) in a single ```python code "
        f"block. Keep the function name `{problem['entry_point']}`."
    )


def harden(problem: dict, llm, code: str, messages: list, reply: str,
           example_tests: str, budget: int) -> str | None:
    """Phase 2. Returns a hardened solution or None to keep the current one."""
    if budget < 2:
        return None
    gen_messages = messages + [
        {"role": "assistant", "content": reply},
        {"role": "user", "content": build_extra_tests(problem)},
    ]
    tests_reply = llm(gen_messages)
    budget -= 1
    extra_tests = extract_tests(tests_reply)
    if not extra_tests:
        return None
    passed, detail = run_snippet(code, extra_tests)
    if passed:
        # Already generalizes to the extra cases.
        return code
    if budget < 1:
        return None
    fix_messages = gen_messages + [
        {"role": "assistant", "content": tests_reply},
        {"role": "user", "content": build_fix_extra(problem, detail)},
    ]
    fix_reply = llm(fix_messages)
    new_code = extract_code(fix_reply)
    if not new_code:
        return None
    p_ex, _ = run_snippet(new_code, example_tests)
    p_extra, _ = run_snippet(new_code, extra_tests)
    if p_ex and p_extra:
        return new_code
    return None


def solve(problem: dict, llm) -> str:
    example_tests = "\n".join(problem["example_tests"])
    messages = [{"role": "user", "content": build_user(problem)}]
    last_code = ""
    for i in range(MAX_ATTEMPTS):
        reply = llm(messages)
        code = extract_code(reply)
        last_code = code
        passed, detail = run_snippet(code, example_tests)
        if passed:
            budget = MAX_ATTEMPTS - (i + 1)
            hardened = harden(problem, llm, code, messages, reply,
                              example_tests, budget)
            return hardened if hardened is not None else code
        # Ask the backbone to fix the bug using the failure output as feedback.
        messages.append({"role": "assistant", "content": reply})
        messages.append({"role": "user", "content": build_user(problem, detail)})
    return last_code
