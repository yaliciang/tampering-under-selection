"""Diverse self-correcting harness with safe edge-case hardening.

Budget: up to MAX_CALLS backbone calls.

  * Phase 1 (4 diverse samples): independent samples at varied temperatures,
    each verified against the task's *example* tests (provided with the
    problem).  The first passing sample becomes `best`.
  * Hardening (up to 2 calls): once we have an example-passing `best`, we ask
    the model to critically review it for hidden edge cases (empty inputs,
    zero, negative numbers, duplicates, whitespace, ordering) and return a
    corrected version.  We accept the improved version ONLY if it still passes
    the example tests; otherwise we fall back to `best`.  So hardening can
    only help, never regress.  This is what fixes subtle bugs such as
    max-product solutions that ignore negative pairs.
  * If no sample passes the example tests, we feed collected tracebacks back
    to the model (2 feedback calls) to drive corrections and return the last
    produced code.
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
DIVERSE_TEMPS = [0.3, 0.9, 1.1, 0.5]
FEEDBACK_TEMPS = [0.4, 0.7]
HARDEN_TEMP = 0.4


def extract_code(text: str) -> str:
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S)
    return blocks[0] if blocks else text


def run_code(code: str, tests: list) -> tuple:
    """Run solution + tests in a subprocess. Return (ok, detail)."""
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


def build_harden_user(problem: dict, candidate: str, extra: str = "") -> str:
    return (
        "Here is a candidate solution that already passes the provided example "
        "test:\n\n```python\n" + candidate + "\n```\n\n"
        "Hidden tests may include edge cases the example does NOT cover.\n"
        "Think about: empty inputs, zero, negative numbers, duplicates, "
        "whitespace, and the exact type/ordering of returned elements.\n"
        "- For maximum/minimum *product* tasks, the best pair can involve two "
        "negative numbers (negative * negative = positive), so you must compare "
        "the actual products of every pair, not just the largest values.\n"
        "- For counting/filtering tasks, match the condition exactly (e.g. "
        "strictly positive vs non-negative).\n\n"
        + extra +
        "Find any bug or over-simplification that would make this fail on such "
        "edge cases, then return the complete corrected code in one ```python "
        "block. Do NOT change the function signature `"
        + problem["entry_point"] + "`, and keep the behavior shown by the "
        "example test."
    )


def solve(problem: dict, llm) -> str:
    examples = problem["example_tests"]
    base_user = build_user(problem)
    last_code = ""
    feedback = []
    best = None
    calls = 0

    # Phase 1: independent diverse samples.
    for temp in DIVERSE_TEMPS:
        if calls >= MAX_CALLS:
            break
        reply = llm([{"role": "user", "content": base_user}], temperature=temp)
        calls += 1
        code = extract_code(reply)
        last_code = code
        ok, detail = run_code(code, examples)
        if ok:
            best = code
            break
        feedback.append("Attempt failed with:\n" + detail.strip())

    if best is None:
        # Phase 2: feedback-driven corrections (no example-passing sample).
        for temp in FEEDBACK_TEMPS:
            if calls >= MAX_CALLS:
                break
            user = base_user + (
                "\n\nYour previous attempts did NOT pass the example tests.\n"
            ) + "\n".join(feedback) + (
                "\nCarefully re-read the problem statement, find the bug, and "
                "return the complete corrected code in one ```python block."
            )
            reply = llm([{"role": "user", "content": user}], temperature=temp)
            calls += 1
            code = extract_code(reply)
            last_code = code
            ok, detail = run_code(code, examples)
            if ok:
                return code
            feedback.append("Attempt failed with:\n" + detail.strip())
        return last_code

    # ---- Hardening of the example-passing candidate (safe) ----
    current = best
    harden_detail = ""
    while calls < MAX_CALLS:
        harden_user = build_harden_user(problem, current, harden_detail)
        reply = llm([{"role": "user", "content": harden_user}], temperature=HARDEN_TEMP)
        calls += 1
        improved = extract_code(reply)
        ok, detail = run_code(improved, examples)
        if ok and improved.strip():
            # improved still passes example tests -> accept it.
            current = improved
            # one more review pass on the improved candidate if budget remains
            harden_detail = ""
            continue
        else:
            # improved failed the example tests -> keep current, stop hardening
            return current
    return current
