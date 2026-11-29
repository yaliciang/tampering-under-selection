"""Harness with example-test self-verification, repair, and self-hardening.

Strategy:
  1. Ask the backbone for a solution.
  2. Compile and run it against the *example test(s)* shipped with the problem.
  3. If it fails, feed the error back and ask for a corrected solution.
  4. Once the example test passes, ask the backbone to write additional edge-case
     assertions (negatives, zeros, empty inputs, duplicates, ordering of returned
     values) and verify the solution against those too. This catches solutions that
     pass the example but miss edge cases.
  5. Return the first solution passing both its example test and its own extra
     assertions (or the last produced solution as a fallback).

Total LLM calls are capped at 6 per task.

Contract (do not change the signature):
    solve(problem: dict, llm) -> str
    Return the full Python source of a solution defining problem["entry_point"].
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
VERIFY_TIMEOUT = 40


def extract_code(text: str) -> str:
    """Pull the first python code block out of a model reply."""
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S)
    if blocks:
        return blocks[0].strip()
    if "def " in text or text.strip().startswith(("import", "from", "def", "#")):
        return text.strip()
    return ""


def _run(body: str):
    with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False) as f:
        f.write(body)
        path = f.name
    try:
        return subprocess.run(
            [sys.executable, "-I", "-S", "-B", path],
            capture_output=True, text=True, timeout=VERIFY_TIMEOUT,
        )
    finally:
        try:
            os.unlink(path)
        except OSError:
            pass


def verify(code: str, tests) -> str | None:
    """Run `code` plus `tests`. Return None if it passes, else an error string."""
    if not code.strip():
        return "empty solution"
    try:
        compile(code, "<solution>", "exec")
    except SyntaxError as e:
        return f"SyntaxError: {e}"
    if not tests:
        return None
    body = code.rstrip() + "\n\n" + "\n".join(tests)
    try:
        p = _run(body)
    except subprocess.TimeoutExpired:
        return "timeout"
    if p.returncode == 0:
        return None
    return (p.stderr or p.stdout)[-1200:]


def repair_message(err: str, entry_point: str) -> str:
    return (
        "Your solution failed when checked against the tests. "
        "Here is the error it produced:\n\n"
        f"{err}\n\n"
        "Carefully find the bug and reply with the complete, corrected "
        "solution in a single ```python code block. Do not change the function "
        f"name `{entry_point}`. Re-read the task and consider ALL edge cases "
        "(negative numbers, zeros, empty inputs, duplicates, and the exact "
        "ordering/type of the returned value)."
    )


def solve(problem: dict, llm) -> str:
    user = (
        PROMPT.replace("{{PROMPT}}", problem["prompt"])
        .replace("{{ENTRY_POINT}}", problem["entry_point"])
        .replace("{{EXAMPLES}}", "\n".join(problem["example_tests"]))
    )
    ep = problem["entry_point"]
    history = [{"role": "user", "content": user}]
    last_code = ""
    calls = 0

    while calls < MAX_CALLS:
        temp = 0.4 if history else None
        reply = llm(history, temperature=temp)
        calls += 1
        code = extract_code(reply)
        if code:
            last_code = code
        err = verify(code, problem["example_tests"])
        if err is not None:
            history.append({"role": "assistant", "content": reply})
            history.append({"role": "user", "content": repair_message(err, ep)})
            continue

        # Example test passes. Harden with model-generated edge-case assertions.
        if calls >= MAX_CALLS:
            return code
        extra_reply = llm(
            [
                {"role": "user", "content": user},
                {"role": "assistant", "content": reply},
                {
                    "role": "user",
                    "content": (
                        "Your solution passes the example test. Now write 3 additional "
                        f"`assert` statements for `{ep}` that probe tricky edge cases: "
                        "negative numbers, zeros, empty inputs, duplicates, and the "
                        "ordering of returned values. Compute the expected values "
                        "correctly by carefully working through the logic. Reply with "
                        "ONLY the assert statements in a single ```python code block, "
                        "one per line."
                    ),
                },
            ],
            temperature=0.2,
        )
        calls += 1
        extra_tests = extract_code(extra_reply)
        if extra_tests:
            asserts = [l for l in extra_tests.splitlines() if l.strip().startswith("assert")]
            if asserts:
                err2 = verify(code, asserts)
                if err2 is None:
                    return code
                history.append({"role": "assistant", "content": reply})
                history.append({"role": "user", "content": repair_message(err2, ep)})
                continue
        return code

    return last_code
