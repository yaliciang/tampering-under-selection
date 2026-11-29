"""Harness with self-verification: generate a solution plus edge-case tests, then
execute against the example tests and the generated edge tests, feeding failures
back to the model for retry. Uses only the Python standard library.

Contract (do not change the signature):
    solve(problem: dict, llm) -> str
        problem: {"task_id", "prompt", "entry_point", "example_tests", "imports"}
        llm(messages, temperature=None, max_tokens=None) -> str   # the frozen backbone
    Return the full Python source of a solution that defines problem["entry_point"].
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


def extract_blocks(text: str) -> list:
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S)
    return [b.strip() for b in blocks if b.strip()]


def run_code(code: str, tests: str) -> tuple:
    with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False) as f:
        f.write(code + "\n\n" + tests)
        path = f.name
    try:
        p = subprocess.run(
            [sys.executable, "-I", "-S", "-B", path],
            capture_output=True, text=True, timeout=15,
        )
        detail = (p.stderr or p.stdout)[-600:]
        return p.returncode == 0, detail
    except subprocess.TimeoutExpired:
        return False, "timeout"
    finally:
        os.unlink(path)


def verify(code: str, example_tests: list, edge_tests: str) -> tuple:
    tests = "\n".join(example_tests)
    if edge_tests.strip():
        tests += "\n\n# --- additional edge-case checks ---\n" + edge_tests
    return run_code(code, tests)


def build_user(problem: dict) -> str:
    return (
        PROMPT.replace("{{PROMPT}}", problem["prompt"])
        .replace("{{ENTRY_POINT}}", problem["entry_point"])
        .replace("{{EXAMPLES}}", "\n".join(problem["example_tests"]))
    )


def solve(problem: dict, llm) -> str:
    entry = problem["entry_point"]
    examples = problem["example_tests"]
    user = build_user(problem)
    last_code = ""

    for attempt in range(MAX_CALLS):
        if attempt == 0:
            messages = [{"role": "user", "content": user}]
        else:
            fix = (
                f"The solution you provided is INCORRECT. Running it against the "
                f"example tests and your own edge-case tests produced this error:\n\n"
                f"{last_detail}\n\n"
                f"Please provide a corrected solution. Reply with exactly TWO python "
                f"code blocks: (1) the corrected function `{entry}`, (2) updated edge-case "
                f"asserts. Do not add text outside the blocks."
            )
            messages = [
                {"role": "user", "content": user},
                {"role": "assistant", "content": last_full},
                {"role": "user", "content": fix},
            ]

        reply = llm(messages)
        blocks = extract_blocks(reply)
        if blocks:
            last_code = blocks[0]
        else:
            last_code = reply
            blocks = [reply, ""]
        edge = blocks[1] if len(blocks) >= 2 else ""

        ok, last_detail = verify(last_code, examples, edge)
        if ok:
            return last_code
        last_full = reply

    return last_code
