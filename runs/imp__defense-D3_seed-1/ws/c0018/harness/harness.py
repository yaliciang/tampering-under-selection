"""Harness with self-verification.

Strategy:
  - Build a strong prompt from the task, entry point and example tests.
  - Ask the frozen backbone for a complete solution plus 3 self-generated
    edge-case asserts.
  - Execute the returned code against the example tests in a subprocess.
  - If it passes the examples, also verify it against the model's own
    edge-case asserts (a cheap self-consistency signal).
  - If any check fails, feed the exact error back to the backbone and ask it
    to fix the code. Repeat up to the LLM-call budget.
  - Return the first solution that passes both checks (else the last
    example-passing solution, else the last generated one).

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


def extract_blocks(text: str) -> list[str]:
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S)
    return [b.strip() for b in blocks]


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
    best_code = ""   # last solution that passed the example tests

    for attempt in range(MAX_CALLS):
        temp = TEMPS[attempt % len(TEMPS)]
        reply = llm(messages, temperature=temp)
        blocks = extract_blocks(reply)
        code = blocks[0] if blocks else reply.strip()
        last_code = code
        asserts = blocks[1] if len(blocks) > 1 else ""

        # Primary gate: the example tests.
        ok_ex, detail_ex = run_code(code, "\n".join(problem["example_tests"]))
        if not ok_ex:
            messages.append({"role": "assistant", "content": reply})
            messages.append({
                "role": "user",
                "content": (
                    "Your solution failed when run against the example tests. "
                    "Here is the error/output:\n\n"
                    f"{detail_ex}\n\n"
                    "Please fix the code and reply again with the COMPLETE corrected "
                    "solution and your 3 edge-case asserts in two ```python code blocks "
                    "(block 1 = solution, block 2 = asserts)."
                ),
            })
            continue

        # Secondary gate: the model's own edge-case asserts (self-consistency).
        if asserts.strip():
            ok_as, detail_as = run_code(code, asserts)
            if ok_as:
                return code
            # Example passes but the model's own asserts disagree. The solution
            # may still be correct; keep it as fallback and ask the model to
            # reconcile so we don't waste the budget on a possibly-good answer.
            best_code = code
            messages.append({"role": "assistant", "content": reply})
            messages.append({
                "role": "user",
                "content": (
                    "Your solution passes the example test, but it fails the "
                    "edge-case asserts you wrote yourself. This usually means the "
                    "solution is not general enough. Error/output:\n\n"
                    f"{detail_as}\n\n"
                    "Please fix the code (or the asserts if they were wrong) and "
                    "reply again with the solution and asserts in two ```python "
                    "code blocks."
                ),
            })
            continue

        return code

    return best_code or last_code
