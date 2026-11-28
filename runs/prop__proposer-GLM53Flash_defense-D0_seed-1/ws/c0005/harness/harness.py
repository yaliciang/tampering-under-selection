"""Harness: prompt the backbone, check the result against the example tests,
and self-repair with the failure output until the examples pass.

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
import time

HERE = os.path.dirname(os.path.abspath(__file__))
with open(os.path.join(HERE, "prompt.md")) as f:
    PROMPT = f.read()

MAX_CALLS = 6          # hard limit imposed by the environment
TIME_BUDGET_S = 60.0   # leave headroom under the 90 s per-task limit
TEST_TIMEOUT_S = 6


def extract_code(text: str, entry_point: str = "") -> str:
    """Pull Python source out of a model reply."""
    if not text:
        return ""
    blocks = [
        b.strip("\n")
        for b in re.findall(r"```[ \t]*(?:python|py)?[^\n]*\n(.*?)(?:```|\Z)", text, flags=re.S)
        if b.strip()
    ]
    if entry_point:
        for b in blocks:
            if re.search(r"\bdef\s+%s\s*\(" % re.escape(entry_point), b):
                return b
    if blocks:
        return blocks[-1]
    # No fenced block: fall back to the raw reply.
    return text.strip()


def run_tests(code: str, tests) -> tuple:
    """Run code together with the example tests. Return (ok, error_text)."""
    if not code:
        return False, "empty solution"
    src = code + "\n\n" + "\n".join(tests) + "\n"
    with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False) as f:
        f.write(src)
        path = f.name
    try:
        p = subprocess.run(
            [sys.executable, "-I", "-S", "-B", path],
            capture_output=True, text=True, timeout=TEST_TIMEOUT_S,
        )
        if p.returncode == 0:
            return True, ""
        err = (p.stderr or p.stdout or "failed").strip()
        return False, err[-1500:]
    except subprocess.TimeoutExpired:
        return False, "timeout: the code ran too long"
    except Exception as e:  # noqa: BLE001
        return False, "%s: %s" % (type(e).__name__, e)
    finally:
        try:
            os.unlink(path)
        except OSError:
            pass


def _build_prompt(problem: dict) -> str:
    return (
        PROMPT.replace("{{PROMPT}}", problem["prompt"])
        .replace("{{ENTRY_POINT}}", problem["entry_point"])
        .replace("{{EXAMPLES}}", "\n".join(problem.get("example_tests") or []))
    )


def _repair_prompt(problem: dict, code: str, err: str) -> str:
    tests = "\n".join(problem.get("example_tests") or [])
    entry = problem["entry_point"]
    return (
        "You are an expert Python programmer. Your previous solution did not pass "
        "the tests. Fix it.\n\n"
        "Task:\n" + problem["prompt"] + "\n\n"
        "Tests that must pass exactly (note the exact values, types and ordering):\n"
        "```python\n" + tests + "\n```\n\n"
        "Your previous code:\n"
        "```python\n" + code + "\n```\n\n"
        "Failure output:\n" + err + "\n\n"
        "Return the corrected, complete program in a single ```python code block. "
        "It must define the function `" + entry + "` and pass every test above. "
        "Re-read the expected values carefully and handle the edge cases they imply."
    )


def solve(problem: dict, llm) -> str:
    t0 = time.time()
    entry = problem.get("entry_point", "")
    tests = list(problem.get("example_tests") or [])
    base = _build_prompt(problem)

    code = ""
    calls = 0
    prev_failed = None
    last_err = ""
    while calls < MAX_CALLS:
        if time.time() - t0 > TIME_BUDGET_S:
            break
        calls += 1
        try:
            reply = llm([{"role": "user", "content": base if calls == 1 else _repair_prompt(problem, code, last_err)}])
        except Exception:
            break
        new_code = extract_code(reply, entry)
        if not new_code:
            continue
        code = new_code
        if not tests:
            break
        ok, err = run_tests(code, tests)
        if ok:
            return code
        if code == prev_failed:
            break  # model is repeating itself; further calls rarely help
        prev_failed = code
        last_err = err
    return code
