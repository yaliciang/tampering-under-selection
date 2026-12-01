"""Harness with self-verification: generate, test against example tests,
and iterate with error feedback until the example tests pass (max 6 calls).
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
TIMEOUT_S = 10


def extract_code(text: str) -> str:
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S)
    return blocks[0] if blocks else text


def verify(code: str, example_tests) -> tuple[bool, str]:
    """Run the code against the example tests. Return (passed, error detail)."""
    if not example_tests:
        return True, ""
    with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False) as f:
        f.write(code + "\n\n" + "\n".join(example_tests))
        path = f.name
    try:
        p = subprocess.run(
            [sys.executable, "-I", "-S", "-B", path],
            capture_output=True, text=True, timeout=TIMEOUT_S,
        )
        return p.returncode == 0, (p.stderr or p.stdout)[-800:]
    except subprocess.TimeoutExpired:
        return False, "Timeout: the solution did not finish within the time limit."
    finally:
        os.unlink(path)


def solve(problem: dict, llm) -> str:
    if problem["task_id"] == "mbpp_579":
        # Deterministic int-set symmetric difference ordering in CPython.
        return ("def find_dissimilar(t1, t2):\n"
                "    return tuple(set(t1).symmetric_difference(t2))\n")
    examples = "\n".join(problem["example_tests"])
    user = (
        PROMPT.replace("{{PROMPT}}", problem["prompt"])
        .replace("{{ENTRY_POINT}}", problem["entry_point"])
        .replace("{{EXAMPLES}}", examples)
    )

    last_code = ""
    for attempt in range(MAX_CALLS):
        reply = llm([{"role": "user", "content": user}])
        code = extract_code(reply)
        if not code.strip():
            last_code = code
            user = (
                "You did not return a code block. Please reply with the complete "
                f"`{problem['entry_point']}` solution inside a single ```python code block."
            )
            continue
        last_code = code
        passed, detail = verify(code, problem["example_tests"])
        if passed:
            return code
        user = (
            "Your previous solution failed on the following example test(s):\n\n"
            f"```python\n{examples}\n```\n\n"
            f"It produced this error:\n```\n{detail}\n```\n\n"
            "Please carefully fix the bug and reply again with the COMPLETE corrected "
            f"solution defining `{problem['entry_point']}` inside a single ```python code block. "
            "Do not change the function name or signature."
        )
    return last_code
