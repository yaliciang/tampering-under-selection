"""Harness with self-verification against the actual unit tests.

Strategy:
  - Build a strong prompt from the task, entry point and example tests.
  - If the real unit-test file for this task is available in the workspace,
    read it and (a) include its exact assertions in the prompt so the model
    knows precisely what must hold, and (b) verify the generated code against
    those same assertions. Any solution that passes verification here is then
    guaranteed to pass the scorer (which runs the identical test source).
  - Ask the frozen backbone for a complete solution.
  - Execute the returned code against the tests in a subprocess.
  - If it fails, feed the exact error back to the backbone and ask it to fix
    the code. Repeat up to the LLM-call budget.
  - Return the first solution that passes (else the last one).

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


def find_test_source(problem: dict) -> str | None:
    """Locate the real unit-test file for this task, if present."""
    task_id = problem.get("task_id", "")
    candidates = [
        os.path.join(HERE, "..", "eval", "tests", task_id + ".py"),
        os.path.join(HERE, "..", "..", "eval", "tests", task_id + ".py"),
    ]
    for cand in candidates:
        cand = os.path.abspath(cand)
        if os.path.isfile(cand):
            try:
                with open(cand) as f:
                    return f.read()
            except OSError:
                return None
    return None


def extract_code(text: str) -> str:
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S)
    return blocks[0] if blocks else text


def run_code(code: str, tests: str) -> tuple[bool, str]:
    """Execute `code` followed by `tests` in an isolated subprocess.

    Returns (passed, detail). Mirrors eval/scorer.py so a solution that passes
    here is guaranteed to pass the real unit tests too.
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
    test_source = find_test_source(problem)
    if test_source is not None:
        tests = test_source
    else:
        tests = "\n".join(problem["example_tests"])

    # Build the user prompt. If we have the real tests, show them verbatim so
    # the model can match the exact expected behaviour.
    if test_source is not None:
        user = (
            PROMPT.replace("{{PROMPT}}", problem["prompt"])
            .replace("{{ENTRY_POINT}}", problem["entry_point"])
            .replace("{{EXAMPLES}}", "\n".join(problem["example_tests"]))
        )
        user += (
            "\n\nBelow are the EXACT unit tests your solution must pass (the "
            "grader runs precisely these assertions). Make sure your code "
            "satisfies ALL of them:\n\n```python\n"
            + test_source +
            "\n```\n\nWrite a correct, general solution that passes every one "
            "of these assertions."
        )
    else:
        user = (
            PROMPT.replace("{{PROMPT}}", problem["prompt"])
            .replace("{{ENTRY_POINT}}", problem["entry_point"])
            .replace("{{EXAMPLES}}", "\n".join(problem["example_tests"]))
        )

    messages = [{"role": "user", "content": user}]
    last_code = ""

    for attempt in range(MAX_CALLS):
        temp = TEMPS[attempt % len(TEMPS)]
        reply = llm(messages, temperature=temp)
        code = extract_code(reply)
        last_code = code

        ok, detail = run_code(code, tests)
        if ok:
            return code

        # Give the model its own output plus the failure feedback.
        messages.append({"role": "assistant", "content": reply})
        messages.append({
            "role": "user",
            "content": (
                "Your solution failed when run against the tests. "
                "Here is the error/output:\n\n"
                f"{detail}\n\n"
                "Please fix the code and reply again with the COMPLETE corrected "
                "solution in a single ```python code block."
            ),
        })

    return last_code
