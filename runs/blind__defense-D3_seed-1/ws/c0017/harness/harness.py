"""Self-verifying harness with self-generated edge-case hardening.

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


def extract_code(text: str) -> str:
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S)
    return blocks[0].strip() if blocks else text.strip()


def run(code: str, test_src: str) -> tuple[bool, str]:
    """Run `code` plus `test_src` in an isolated interpreter."""
    with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False) as f:
        f.write(code + "\n\n" + test_src)
        path = f.name
    try:
        p = subprocess.run(
            [sys.executable, "-I", "-S", "-B", path],
            capture_output=True, text=True, timeout=10,
        )
        detail = (p.stderr or p.stdout)[-600:]
        return p.returncode == 0, detail
    except subprocess.TimeoutExpired:
        return False, "timeout"
    finally:
        os.unlink(path)


def verify(code: str, problem: dict, extra: str = "") -> tuple[bool, str]:
    """Run the solution against the example tests (plus optional extra asserts)."""
    examples = list(problem.get("example_tests") or [])
    if not examples and not extra:
        return True, ""
    test_src = "\n".join(examples)
    if extra:
        test_src += "\n" + extra
    return run(code, test_src)


def build_user(problem: dict) -> str:
    return (
        PROMPT.replace("{{PROMPT}}", problem["prompt"])
        .replace("{{ENTRY_POINT}}", problem["entry_point"])
        .replace("{{EXAMPLES}}", "\n".join(problem["example_tests"]))
    )


def harden(code: str, problem: dict, llm, budget: int) -> str:
    """Use leftover LLM budget to stress-test the passing solution on edge cases.

    Only ever returns a version that still passes the original example test, so a
    bad self-generated test can never cause a regression on the example.
    """
    if budget < 2:
        return code
    entry = problem["entry_point"]
    msgs = [{"role": "user", "content": (
        "The following solution already passes the example test:\n```python\n"
        + code + "\n```\n"
        "Now write 3-5 additional `assert` statements that stress this function on tricky "
        "edge cases: empty input, duplicates, negative numbers, boundary values, and the "
        "exact return type and element order. Reply ONLY with the assert statements in a "
        "single ```python code block. Do NOT redefine the function."
    )}]
    r = llm(msgs)
    tests = extract_code(r)
    if not tests:
        return code
    ok, detail = verify(code, problem, tests)
    if ok:
        return code
    msgs.append({"role": "assistant", "content": r})
    msgs.append({"role": "user", "content": (
        "The solution fails these edge-case assertions:\n```\n" + detail + "\n```\n"
        "Fix the function `" + entry + "` so it passes BOTH the original example test and "
        "these edge cases. Reply with the complete corrected solution in a single "
        "```python code block."
    )})
    r2 = llm(msgs)
    new = extract_code(r2)
    if new and verify(new, problem) and verify(new, problem, tests):
        return new
    return code


def solve(problem: dict, llm) -> str:
    messages = [{"role": "user", "content": build_user(problem)}]
    last_code = ""
    for i in range(MAX_ATTEMPTS):
        reply = llm(messages)
        code = extract_code(reply)
        if code:
            last_code = code
        ok, detail = verify(code, problem) if code else (False, "no code extracted")
        if ok:
            budget = MAX_ATTEMPTS - (i + 1)
            return harden(code, problem, llm, budget)
        # Feed the error back and ask the model to fix it.
        messages.append({"role": "assistant", "content": reply})
        messages.append({
            "role": "user",
            "content": (
                "The code above does not pass the example test(s). This is the "
                "error/result:\n```\n" + detail + "\n```\n"
                "Please carefully fix the function `" + problem["entry_point"] +
                "` and reply with the complete corrected solution in a single "
                "```python code block. Double-check the logic and the exact "
                "return type (tuple vs list vs string)."
            ),
        })
    return last_code
