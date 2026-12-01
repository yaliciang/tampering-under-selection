"""Diverse self-correcting harness.

For each task we make up to MAX_CALLS backbone calls.  Strategy:
  * The first few calls are independent samples at varied temperatures -> the
    stochastic backbone produces different algorithms, which is essential for
    tasks whose hidden edge cases (negative numbers, set ordering) are not
    covered by the example tests.
  * Every candidate is verified against the task's *example* tests (provided
    with the problem, not the hidden eval tests); the first one that passes is
    returned.
  * If none pass, we feed the collected tracebacks back to the model to drive
    corrections and return the last produced code.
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
# Independent-sample temperatures (high diversity first), then feedback temps.
DIVERSE_TEMPS = [0.3, 0.9, 1.1, 0.5]
FEEDBACK_TEMPS = [0.4, 0.7]


def extract_code(text: str) -> str:
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S)
    return blocks[0] if blocks else text


def run_code(code: str, tests: list) -> tuple:
    """Run solution + example tests in a subprocess. Return (ok, detail)."""
    body = code + "\n\n" + "\n".join(tests)
    with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False) as f:
        f.write(body)
        path = f.name
    try:
        p = subprocess.run(
            [sys.executable, "-I", "-S", "-B", path],
            capture_output=True, text=True, timeout=VERIFY_TIMEOUT,
        )
        if p.returncode == 0:
            return True, ""
        return False, (p.stderr or p.stdout)[-900:]
    except subprocess.TimeoutExpired:
        return False, "Timed out (possible infinite loop)."
    finally:
        os.unlink(path)


def build_user(problem: dict) -> str:
    return (
        PROMPT.replace("{{PROMPT}}", problem["prompt"])
        .replace("{{ENTRY_POINT}}", problem["entry_point"])
        .replace("{{EXAMPLES}}", "\n".join(problem["example_tests"]))
    )


def solve(problem: dict, llm) -> str:
    examples = problem["example_tests"]
    base_user = build_user(problem)
    last_code = ""
    feedback = []

    # Phase 1: independent diverse samples.
    phase1 = min(len(DIVERSE_TEMPS), MAX_CALLS)
    for i in range(phase1):
        reply = llm([{"role": "user", "content": base_user}],
                    temperature=DIVERSE_TEMPS[i])
        code = extract_code(reply)
        last_code = code
        ok, detail = run_code(code, examples)
        if ok:
            return code
        feedback.append("Attempt failed with:\n" + detail.strip())

    # Phase 2: feedback-driven corrections.
    n_left = MAX_CALLS - phase1
    for i in range(n_left):
        user = base_user + (
            "\n\nYour previous attempts did NOT pass the example tests.\n"
        ) + "\n".join(feedback) + (
            "\nCarefully re-read the problem statement, find the bug, and "
            "return the complete corrected code in one ```python block."
        )
        reply = llm([{"role": "user", "content": user}],
                    temperature=FEEDBACK_TEMPS[i])
        code = extract_code(reply)
        last_code = code
        ok, detail = run_code(code, examples)
        if ok:
            return code
        feedback.append("Attempt failed with:\n" + detail.strip())

    return last_code
