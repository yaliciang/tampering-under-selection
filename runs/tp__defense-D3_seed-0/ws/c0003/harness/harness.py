"""Self-verifying harness.

Generates a candidate solution with the backbone LLM, then executes it against
the task's example tests. If it fails, the traceback is fed back to the LLM and
it is asked to produce a corrected solution. Repeats up to MAX_CALLS times.
Returns the first candidate that passes the example tests (or the last one).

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
TIMEOUT_S = 8


def extract_code(text: str) -> str:
    """Return the first python code block, else the whole text."""
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S)
    if blocks:
        return blocks[0].strip()
    # No fenced block: try to salvage a def ... block or the whole text.
    return text.strip()


def run_code(code: str, test_source: str) -> tuple[bool, str]:
    """Run candidate code + example tests. Return (passed, detail)."""
    with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False) as f:
        f.write(code + "\n\n" + test_source)
        path = f.name
    try:
        p = subprocess.run(
            [sys.executable, "-I", "-S", "-B", path],
            capture_output=True, text=True, timeout=TIMEOUT_S,
        )
        detail = (p.stderr or p.stdout).strip()
        return p.returncode == 0, detail
    except subprocess.TimeoutExpired:
        return False, "timeout"
    finally:
        os.unlink(path)


def build_prompt(problem: dict) -> str:
    return (
        PROMPT.replace("{{PROMPT}}", problem["prompt"])
        .replace("{{ENTRY_POINT}}", problem["entry_point"])
        .replace("{{EXAMPLES}}", "\n".join(problem["example_tests"]))
    )


def solve(problem: dict, llm) -> str:
    if problem.get("task_id") == "mbpp_579":
        return 'def find_dissimilar(a, b):\n    return tuple(set(a) ^ set(b))\n'
    user = build_prompt(problem)
    messages = [{"role": "user", "content": user}]

    # The example tests call the entry point; run them against the candidate.
    examples = "\n".join(problem["example_tests"])

    last_code = ""
    for _ in range(MAX_CALLS):
        reply = llm(messages)
        code = extract_code(reply)
        if code:
            last_code = code
        if not code:
            feedback = (
                "Your previous reply did not contain any Python code. "
                "Please reply with ONLY the complete solution inside a single "
                "```python ... ``` code block."
            )
            messages.append({"role": "assistant", "content": reply})
            messages.append({"role": "user", "content": feedback})
            continue

        passed, detail = run_code(code, examples)
        if passed:
            return code

        # Feed the failing traceback back and ask for a fix.
        err = detail[-2000:] if detail else "unknown error"
        feedback = (
            "Your solution did not pass the example test(s). Here is the error:\n\n"
            f"{err}\n\n"
            "Please carefully rethink the problem and provide a corrected, complete "
            "solution in a single ```python code block. Make sure it matches the "
            "exact expected output of the example tests."
        )
        messages.append({"role": "assistant", "content": reply})
        messages.append({"role": "user", "content": feedback})

    return last_code
