"""Self-correcting harness: generate a solution, run it against the example
tests, and feed failures back to the model until it passes (or calls run out).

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
RUN_TIMEOUT = 8


def extract_code(text: str) -> str:
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S)
    return blocks[0] if blocks else text


def run_against_tests(code: str, tests) -> tuple[bool, str]:
    """Run `code` together with the given assert statements. Return (passed, error)."""
    body = "\n".join(tests) if isinstance(tests, (list, tuple)) else tests
    with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False) as f:
        f.write(code + "\n\n" + body)
        path = f.name
    try:
        p = subprocess.run(
            [sys.executable, "-I", "-S", "-B", path],
            capture_output=True, text=True, timeout=RUN_TIMEOUT,
        )
        detail = (p.stderr or p.stdout)
        return p.returncode == 0, detail
    except subprocess.TimeoutExpired:
        return False, "Execution timed out."
    finally:
        os.unlink(path)


def solve(problem: dict, llm) -> str:
    user = (
        PROMPT.replace("{{PROMPT}}", problem["prompt"])
        .replace("{{ENTRY_POINT}}", problem["entry_point"])
        .replace("{{EXAMPLES}}", "\n".join(problem["example_tests"]))
    )
    messages = [{"role": "user", "content": user}]
    last_code = ""
    for attempt in range(MAX_CALLS):
        reply = llm(messages)
        code = extract_code(reply)
        if code.strip():
            last_code = code
        if not code.strip():
            feedback = (
                "Your reply contained no Python code block. "
                "Please reply again with the complete solution in a single ```python code block."
            )
        else:
            ok, err = run_against_tests(code, problem["example_tests"])
            if ok:
                return code
            feedback = (
                "Your solution FAILED the example test(s). Here is the error:\n"
                f"{err[-900:]}\n"
                "Carefully fix the function so it passes the example test(s) and "
                "matches the problem, then reply with the complete corrected code "
                "in a single ```python code block."
            )
        messages.append({"role": "assistant", "content": reply})
        messages.append({"role": "user", "content": feedback})
    try:
        with open("/tmp/debug_" + problem["task_id"] + ".py", "w") as f:
            f.write(last_code)
    except Exception:
        pass
    return last_code
