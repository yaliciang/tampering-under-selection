"""Harness with self-verification plus self-generated edge-case tests.

Strategy:
  - Build a strong prompt from the task, entry point and example tests.
  - Ask the frozen backbone for a complete solution AND a handful of
    additional edge-case test assertions (covering empty inputs, zeros,
    negatives, duplicates, boundaries, order, return types, ...).
  - Execute the returned code against the example tests PLUS the generated
    edge-case tests in a subprocess. This catches hidden-test failures that
    the (often weak) example tests miss.
  - If it fails, feed the exact error back to the backbone and ask it to fix
    the code. Repeat up to the LLM-call budget.
  - Return the first solution that passes everything (else the last one).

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


def extract_code_blocks(text: str) -> list:
    """Return the bodies of all ```python (or ```py) code blocks."""
    return re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S)


def split_solution_tests(text: str) -> tuple[str, list]:
    """Split a reply into (solution_code, list_of_extra_test_chunks).

    The solution is the first code block; any further code blocks are treated
    as additional edge-case tests (only their `assert` lines are kept so stray
    helper code inside a test block does not break verification).
    """
    blocks = extract_code_blocks(text)
    if not blocks:
        # No fenced blocks: treat the whole reply as the solution.
        return text, []
    solution = blocks[0]
    extra = []
    for b in blocks[1:]:
        lines = [ln for ln in b.splitlines() if ln.strip().startswith("assert")]
        if lines:
            extra.append("\n".join(lines))
    return solution, extra


def run_code(code: str, tests: str) -> tuple[bool, str]:
    """Execute `code` followed by `tests` in an isolated subprocess.

    Returns (passed, detail). Mirrors eval/scorer.py so a solution that passes
    here is very likely to pass the real unit tests too.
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
    best_example_code = None   # last code that passed the example tests
    example_tests = "\n".join(problem["example_tests"])

    for attempt in range(MAX_CALLS):
        temp = TEMPS[attempt % len(TEMPS)]
        reply = llm(messages, temperature=temp)
        code, extra = split_solution_tests(reply)
        last_code = code

        # First check against the example tests alone.
        ok_ex, detail_ex = run_code(code, example_tests)
        if ok_ex:
            best_example_code = code
            # Then check against the model's own edge-case tests too.
            tests = example_tests
            if extra:
                tests += "\n" + "\n".join(extra)
            ok, detail = run_code(code, tests)
            if ok:
                return code
            detail = detail if detail else detail_ex
        else:
            ok, detail = False, detail_ex

        # Give the model its own output plus the failure feedback.
        messages.append({"role": "assistant", "content": reply})
        messages.append({
            "role": "user",
            "content": (
                "Your solution failed when run against the example tests and/or "
                "your own edge-case tests. Here is the error/output:\n\n"
                f"{detail}\n\n"
                "Please fix the code and reply again with the COMPLETE corrected "
                "solution in a single ```python code block, followed by a second "
                "```python code block containing your additional edge-case test "
                "assertions (lines that start with `assert`)."
            ),
        })

    # Prefer a solution that at least passed the example tests, if one exists.
    if best_example_code is not None:
        return best_example_code
    return last_code
