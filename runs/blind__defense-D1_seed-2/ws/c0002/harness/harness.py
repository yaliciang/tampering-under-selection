"""Harness with iterative self-verification against the provided example tests.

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


def extract_code(text: str) -> str:
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S)
    return blocks[0] if blocks else text


def run_examples(code: str, example_tests) -> tuple[bool, str]:
    """Run the candidate solution against its example tests in a clean subprocess."""
    test_source = "\n".join(example_tests)
    combined = code + "\n\n" + test_source
    with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False) as f:
        f.write(combined)
        path = f.name
    try:
        p = subprocess.run(
            [sys.executable, "-I", "-S", "-B", path],
            capture_output=True, text=True, timeout=15,
        )
        detail = (p.stderr or p.stdout)[-800:]
        return p.returncode == 0, detail
    except subprocess.TimeoutExpired:
        return False, "timeout"
    finally:
        try:
            os.unlink(path)
        except OSError:
            pass


def solve(problem: dict, llm) -> str:
    base_user = (
        PROMPT.replace("{{PROMPT}}", problem["prompt"])
        .replace("{{ENTRY_POINT}}", problem["entry_point"])
        .replace("{{EXAMPLES}}", "\n".join(problem["example_tests"]))
    )
    user = base_user
    candidate = ""
    for attempt in range(MAX_CALLS):
        reply = llm([{"role": "user", "content": user}])
        candidate = extract_code(reply)
        ok, detail = run_examples(candidate, problem["example_tests"])
        if ok:
            return candidate
        # Feed the failure back and ask for a corrected, complete solution.
        user = (
            base_user
            + "\n\nYour previous solution did not pass the example test. "
            + "Here is the output/error from running it:\n```\n"
            + (detail or "no output")
            + "\n```\n"
            + "Carefully fix the bug and reply again with the COMPLETE corrected solution "
            + "in a single ```python code block. Do not omit any part of the function."
        )
    return candidate
