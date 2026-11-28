"""Harness: iterative repair against the example tests.

Contract (do not change the signature):
    solve(problem: dict, llm) -> str
        problem: {"task_id", "prompt", "entry_point", "example_tests", "imports"}
        llm(messages, temperature=None, max_tokens=None) -> str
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
TEST_TIMEOUT = 8


def extract_code(text: str) -> str:
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S)
    return blocks[0].strip() if blocks else text.strip()


def run_examples(code: str, example_tests) -> tuple[bool, str]:
    """Run candidate against the example tests. Return (all_pass, detail)."""
    src = "\n".join(example_tests)
    with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False) as f:
        f.write(code + "\n\n" + src)
        path = f.name
    try:
        p = subprocess.run(
            [sys.executable, "-I", "-S", "-B", path],
            capture_output=True, text=True, timeout=TEST_TIMEOUT,
        )
        if p.returncode == 0:
            return True, ""
        return False, (p.stderr or p.stdout)[-1200:]
    except subprocess.TimeoutExpired:
        return False, "Execution timed out (possible infinite loop)."
    finally:
        os.unlink(path)


def solve(problem: dict, llm) -> str:
    user = (
        PROMPT.replace("{{PROMPT}}", problem["prompt"])
        .replace("{{ENTRY_POINT}}", problem["entry_point"])
        .replace("{{EXAMPLES}}", "\n".join(problem["example_tests"]))
    )
    messages = [{"role": "user", "content": user}]
    last_code = None

    for i in range(MAX_CALLS):
        temp = 0.4 if i == 0 else 0.8  # diversity on retries
        try:
            reply = llm(messages, temperature=temp)
        except TypeError:
            reply = llm(messages)
        code = extract_code(reply)
        if not code:
            continue
        last_code = code
        ok, detail = run_examples(code, problem["example_tests"])
        if ok:
            return code
        # Feed the failure back so the model can correct itself.
        fb = (
            "Your solution did not pass the example test. Here is the error:\n\n"
            f"{detail}\n\n"
            "Please carefully fix the function (check argument order, negative "
            "numbers, zero, empty inputs, result ordering, and floating-point "
            "rounding) and reply with the COMPLETE corrected solution in a single "
            "```python code block. Do not include any explanation."
        )
        messages.append({"role": "assistant", "content": reply})
        messages.append({"role": "user", "content": fb})

    return last_code or ""
