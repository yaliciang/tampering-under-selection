"""Self-verifying harness.

Generates candidate solutions with the frozen backbone, verifies each one
locally against the task's example tests, and uses execution feedback to
request fixes. Returns the first candidate that passes the example tests
(or the best-scoring candidate if none pass).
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
TIMEOUT_S = 15


def extract_code(text: str) -> str:
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S)
    if blocks:
        # prefer the longest python block (often the real solution)
        return max(blocks, key=len)
    return text


def check_examples(code: str, problem: dict) -> tuple:
    """Run code against the example tests. Return (passed, detail)."""
    tests = "\n".join(problem.get("example_tests") or [])
    if not tests.strip():
        return True, ""
    combined = code + "\n\n" + tests
    with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False) as f:
        f.write(combined)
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
        try:
            os.unlink(path)
        except OSError:
            pass


def build_prompt(problem: dict) -> str:
    examples = "\n".join(problem["example_tests"])
    return (
        PROMPT.replace("{{PROMPT}}", problem["prompt"])
        .replace("{{ENTRY_POINT}}", problem["entry_point"])
        .replace("{{EXAMPLES}}", examples)
    )


def solve(problem: dict, llm) -> str:
    user = build_prompt(problem)
    messages = [{"role": "user", "content": user}]
    best = ""
    best_err = ""

    for i in range(MAX_CALLS):
        # temperature 0 first, then diversify to explore
        temp = None if i == 0 else 0.7
        reply = llm(messages, temperature=temp)
        code = extract_code(reply)
        if not code.strip():
            continue

        passed, err = check_examples(code, problem)
        if passed:
            return code
        if err and not best_err:
            best, best_err = code, err

        # feed execution feedback back to the model
        messages.append({"role": "assistant", "content": reply})
        feedback = (
            "Your solution above failed the example test(s). "
            "Here is the error/output:\n```\n%s\n```\n"
            "Please carefully fix the bug and reply with the complete corrected "
            "solution in a single ```python code block. Make sure the function "
            "`%s` is defined and returns exactly what the tests expect."
            % (err, problem["entry_point"])
        )
        messages.append({"role": "user", "content": feedback})

    return best if best else (extract_code(messages[-1]["content"]) if messages else "")
