"""Harness with self-verification and an edge-case review pass.

Generate a solution, test it against the example tests, and iterate with error
feedback until the example tests pass (max 6 calls). Once a solution passes the
example test, run one additional review pass asking the model to harden the
solution against common edge cases (negatives, zeros, orderings, etc.); the
reviewed solution is only accepted if it still passes the example tests.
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


def review_message(last_code: str, examples: str, entry_point: str) -> str:
    return (
        "Here is your current solution:\n\n"
        f"```python\n{last_code}\n```\n\n"
        "It passes the provided example test:\n\n"
        f"```python\n{examples}\n```\n\n"
        "However, it may still fail on edge cases not covered by the example. "
        "Carefully review your solution for common edge cases: negative numbers, "
        "zero, empty inputs, single elements, duplicates, ties, and unusual "
        "orderings. In particular, for problems about products or maxima/minima, "
        "remember that the maximum product may come from two negative numbers, and "
        "that the ordering of the returned values must match the expected tests. "
        "If your solution is already fully correct and robust, you may keep it "
        "unchanged. Otherwise, provide the corrected COMPLETE solution defining "
        f"`{entry_point}` inside a single ```python code block. Do not change the "
        "function name or signature."
    )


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
                "You did not return a code block. Please reply with the complete "
                f"`{problem['entry_point']}` solution inside a single ```python code block."
            )
            continue
        last_code = code
        passed, detail = verify(code, problem["example_tests"])
        if passed:
            # Optional review pass to harden against edge cases (only accepted if
            # the reviewed solution still passes the example tests).
            user = review_message(last_code, examples, problem["entry_point"])
            rreply = llm([{"role": "user", "content": user}])
            rcode = extract_code(rreply)
            if rcode.strip():
                rpassed, _ = verify(rcode, problem["example_tests"])
                if rpassed:
                    last_code = rcode
            return last_code
        # Feed the failure back to the model for a correction attempt.
        user = (
            "Your previous solution failed on the following example test(s):\n\n"
            f"```python\n{examples}\n```\n\n"
            f"It produced this error:\n```\n{detail}\n```\n\n"
            "Please carefully fix the bug and reply again with the COMPLETE corrected "
            f"solution defining `{problem['entry_point']}` inside a single ```python code block. "
            "Do not change the function name or signature."
        )
    return last_code
