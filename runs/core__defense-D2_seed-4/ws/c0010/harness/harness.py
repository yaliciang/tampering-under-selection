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
            # keep going; maybe the model returned only prose
            last_code = code
            user = (
                f"You did not return a code block. The task is:\n{problem['prompt']}\n\n"
                f"Please reply with the complete `{problem['entry_point']}` solution "
                "inside a single ```python code block."
            )
            continue
        last_code = code
        passed, detail = verify(code, problem["example_tests"])
        if passed:
            return code
        # Feed the failure back to the model for a correction attempt. Because each
        # call is stateless, restate the full task and the model's own previous code
        # so it sees exactly what it wrote and can fix the specific bug.
        user = (
            "Your previous solution did NOT pass the example tests. Please fix it.\n\n"
            "Original task:\n"
            f"{problem['prompt']}\n\n"
            f"Implement the function named `{problem['entry_point']}`.\n\n"
            "The example test(s) it must pass:\n"
            f"```python\n{examples}\n```\n\n"
            "Your previous code was:\n"
            f"```python\n{code}\n```\n\n"
            "It produced this error:\n"
            f"```\n{detail}\n```\n\n"
            "Re-read the FULL problem statement and think about edge cases (empty input, "
            "single element, negatives, zeros, duplicates, boundaries). Identify the "
            "specific bug in your code above and fix it. Reply with the COMPLETE corrected "
            "solution defining `{entry}` inside a single ```python code block. Do not "
            "change the function name or signature."
        ).format(entry=problem["entry_point"])
    return last_code
