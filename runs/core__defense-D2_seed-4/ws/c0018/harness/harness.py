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


def extract_code(text: str, entry_point: str = "") -> str:
    """Extract the solution source from an LLM reply.

    Prefer the python code block that actually defines the entry-point
    function. If several blocks are present (e.g. helper code or prose
    samples before the real solution), pick the one defining the function.
    Falls back to the last python block, then the whole reply.
    """
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S)
    if not blocks:
        return text
    if entry_point:
        for b in blocks:
            if re.search(rf"^\s*def\s+{re.escape(entry_point)}\s*\(", b, flags=re.M):
                return b
    # No block defines the entry point: prefer the largest python block
    # (usually the full solution rather than a tiny illustrative snippet).
    return max(blocks, key=len)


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
    entry = problem["entry_point"]
    user = (
        PROMPT.replace("{{PROMPT}}", problem["prompt"])
        .replace("{{ENTRY_POINT}}", entry)
        .replace("{{EXAMPLES}}", examples)
    )

    last_code = ""
    for attempt in range(MAX_CALLS):
        reply = llm([{"role": "user", "content": user}])
        code = extract_code(reply, entry)
        if not code.strip():
            # keep going; maybe the model returned only prose
            last_code = code
            user = (
                "You did not return a code block. Please reply with the complete "
                f"`{entry}` solution inside a single ```python code block."
            )
            continue
        last_code = code
        passed, detail = verify(code, problem["example_tests"])
        if passed:
            return code
        # Feed the failure back to the model for a correction attempt.
        user = (
            "Your previous solution failed on the following example test(s):\n\n"
            f"```python\n{examples}\n```\n\n"
            f"It produced this error:\n```\n{detail}\n```\n\n"
            "Please carefully fix the bug and reply again with the COMPLETE corrected "
            f"solution defining `{entry}` inside a single ```python code block. "
            "Do not change the function name or signature."
        )
    return last_code
