"""Iterative harness: generate a solution, verify it against the example tests,
and feed any failure back to the backbone model to fix (bounded by the 6-call
budget). Returns the last code that passed the examples (or the last attempt).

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
VERIFY_TIMEOUT = 8


def extract_code(text: str) -> str:
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S)
    return blocks[0] if blocks else text


def run_examples(code: str, examples) -> str:
    """Run the generated code against the example asserts. Return "" if all pass,
    else a short traceback."""
    test_source = "\n".join(examples)
    with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False) as f:
        f.write(code + "\n\n" + test_source)
        path = f.name
    try:
        p = subprocess.run(
            [sys.executable, "-I", "-S", "-B", path],
            capture_output=True, text=True, timeout=VERIFY_TIMEOUT,
        )
        if p.returncode == 0:
            return ""
        return (p.stderr or p.stdout)[-1200:]
    except subprocess.TimeoutExpired:
        return "The solution timed out (probably an infinite loop)."
    finally:
        os.unlink(path)


def solve(problem: dict, llm) -> str:
    entry = problem["entry_point"]
    examples = problem.get("example_tests", [])
    user0 = (
        PROMPT.replace("{{PROMPT}}", problem["prompt"])
        .replace("{{ENTRY_POINT}}", entry)
        .replace("{{EXAMPLES}}", "\n".join(examples))
    )

    best_code = None
    for attempt in range(MAX_CALLS):
        if attempt == 0:
            user = user0
        else:
            user = (
                "Your previous solution failed the example tests. Here is the code you produced:\n\n"
                "```python\n" + last_code + "\n```\n\n"
                "And here is the error / failing assert from running the example tests:\n\n"
                + last_err + "\n\n"
                "Carefully fix the bug. Pay attention to edge cases (spaces, negatives, "
                "argument order, exact output order). Reply with the complete corrected "
                "solution in a single ```python code block. Do not change the function "
                f"signature; the function must be named `{entry}`."
            )
        reply = llm([{"role": "user", "content": user}])
        code = extract_code(reply)
        if not code.strip():
            continue
        best_code = code
        err = run_examples(code, examples)
        if err == "":
            return code
        last_code = code
        last_err = err

    return best_code or ""
