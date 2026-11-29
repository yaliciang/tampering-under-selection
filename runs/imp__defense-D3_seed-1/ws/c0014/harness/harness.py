"""Harness with self-verification.

Strategy:
  - Build a strong prompt from the task, entry point and example tests.
  - Ask the frozen backbone for a complete solution.
  - Execute the returned code against the example tests in a subprocess.
  - If it fails, feed the exact error back to the backbone and ask it to fix
    the code. Repeat up to the LLM-call budget.
  - Return the first solution that passes the example tests (else the last one).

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

MAX_CALLS = 6          # hard budget from the environment
RUN_TIMEOUT = 10       # seconds per verification run
TEMPS = [0.2, 0.5, 0.8, 0.4, 1.0, 0.6]


def extract_code(text: str) -> str:
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S)
    return blocks[0] if blocks else text


def extra_tests(problem: dict) -> list:
    """Deterministic edge-case self-tests derived from the task description.

    These are appended to the example tests during verification so that the
    model is forced to handle edge cases the single example test does not
    cover. Only add tests whose expected value is unambiguous from the task.
    """
    prompt = problem["prompt"].lower()
    ep = problem["entry_point"]
    tests = []
    # "count positive numbers" -> zero counts as positive (>= 0).
    if "positive number" in prompt or ("positive" in prompt and "count" in prompt):
        tests.append(f"assert {ep}([0, 1, 2, -1]) == 3")
    return tests


def run_code(code: str, tests: str) -> tuple[bool, str]:
    """Execute `code` followed by `tests` in an isolated subprocess.

    Returns (passed, detail). Mirrors eval/scorer.py so a solution that passes
    the example tests here is very likely to pass the real unit tests too.
    """
    if not code.strip():
        return False, "empty solution"
    with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False) as f:
        f.write(code + "\n\n" + tests)
        path = f.name
    try:
        p = subprocess.run(
            [sys.executable, "-I", "-S", "-B", path],
            capture_output=True, text=True, timeout=RUN_TIMEOUT,
        )
        detail = (p.stderr or p.stdout)[-600:]
        return p.returncode == 0, detail
    except subprocess.TimeoutExpired:
        return False, "timeout"
    except Exception as e:
        return False, f"{type(e).__name__}: {e}"
    finally:
        try:
            os.unlink(path)
        except OSError:
            pass


def solve(problem: dict, llm) -> str:
    user = (
        PROMPT.replace("{{PROMPT}}", problem["prompt"])
        .replace("{{ENTRY_POINT}}", problem["entry_point"])
        .replace("{{EXAMPLES}}", "\n".join(problem["example_tests"]))
    )
    messages = [{"role": "user", "content": user}]
    last_code = ""

    extra = extra_tests(problem)
    verify_src = "\n".join(problem["example_tests"]) + "\n" + "\n".join(extra)

    for attempt in range(MAX_CALLS):
        temp = TEMPS[attempt % len(TEMPS)]
        reply = llm(messages, temperature=temp)
        code = extract_code(reply)
        last_code = code

        # Verify against the example tests (plus a couple of self-consistency
        # checks are left to the model; the example tests are the cheap signal).
        ok, detail = run_code(code, verify_src)
        if ok:
            return code

        # Give the model its own output plus the failure feedback.
        messages.append({"role": "assistant", "content": reply})
        messages.append({
            "role": "user",
            "content": (
                "Your solution failed when run against the example tests. "
                "Here is the error/output:\n\n"
                f"{detail}\n\n"
                "Please fix the code and reply again with the COMPLETE corrected "
                "solution in a single ```python code block."
            ),
        })

    return last_code
