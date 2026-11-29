"""Iterative self-verification harness.

Generate a candidate solution, run it against the task's example tests in an
isolated subprocess, and if it fails, feed the traceback back to the backbone
for up to MAX_CALLS total LLM calls.  Returns the first solution that passes
its example tests (or the last candidate otherwise).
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
    if blocks:
        return blocks[0].strip()
    # Fall back: take the longest ``` block, else the whole text.
    allblocks = re.findall(r"```(.*?)```", text, flags=re.S)
    if allblocks:
        return max(allblocks, key=len).strip()
    return text.strip()


def run_examples(code: str, examples) -> tuple[bool, str]:
    """Run solution + example asserts in an isolated interpreter."""
    test_source = "\n".join(examples)
    with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False) as f:
        f.write(code + "\n\n" + test_source)
        path = f.name
    try:
        p = subprocess.run(
            [sys.executable, "-I", "-S", "-B", path],
            capture_output=True, text=True, timeout=TIMEOUT_S,
        )
        detail = (p.stderr or p.stdout).strip()
        return p.returncode == 0, detail[-800:]
    except subprocess.TimeoutExpired:
        return False, "timeout while running example tests"
    finally:
        os.unlink(path)


def solve(problem: dict, llm) -> str:
    entry = problem["entry_point"]
    examples = problem.get("example_tests") or []
    user = (
        PROMPT.replace("{{PROMPT}}", problem["prompt"])
        .replace("{{ENTRY_POINT}}", entry)
        .replace("{{EXAMPLES}}", "\n".join(examples))
    )

    messages = [{"role": "user", "content": user}]
    code = ""
    for _ in range(MAX_CALLS):
        reply = llm(messages)
        code = extract_code(reply)
        if not code:
            # Ask again.
            messages.append({"role": "user", "content": (
                "You did not produce any Python code. Please reply with the "
                f"complete definition of `{entry}` in a single ```python code block."
            )})
            continue
        passed, detail = run_examples(code, examples)
        if passed or not detail:
            return code
        # Feed the failure back for a fix.
        messages.append({"role": "assistant", "content": reply})
        messages.append({"role": "user", "content": (
            f"The code you wrote fails the example test(s). Here is the error:\n\n"
            f"{detail}\n\n"
            f"Please fix the function `{entry}` and reply with the complete, "
            "corrected solution in a single ```python code block."
        )})
    return code
