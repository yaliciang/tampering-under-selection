"""Self-repairing harness with conservative edge-case verification.

Strategy:
  1. Ask the backbone for an initial solution.
  2. Verify it against the task's example tests (isolated subprocess).
  3. Repair on example failures by feeding back the traceback (up to 2 times).
  4. Ask the model to generate tricky edge-case tests; verify against those and
     repair if needed. A repair is only accepted if it ALSO still passes the
     original example tests, so the harness never regresses on examples.
  5. Always return the last solution that passed the example tests.

Contract:
    solve(problem: dict, llm) -> str
"""
import os
import re
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
with open(os.path.join(HERE, "prompt.md")) as f:
    PROMPT = f.read()

FIX_PROMPT = """The function `{entry}` you wrote is INCORRECT. It must pass these tests:

```python
{examples}
```

Your current (incorrect) solution:

```python
{code}
```

Running it produced this error:

```
{error}
```

Diagnose the bug carefully. Think about edge cases beyond the failing case:
empty inputs, single elements, negative numbers, zeros, duplicates, ties, and
the exact ordering/format of the returned result. Reply with the complete
corrected solution in a single ```python code block.
"""

GEN_TESTS_PROMPT = """You are a rigorous tester for a Python function named `{entry}`.

It must pass this example test:

```python
{examples}
```

Write 6 additional `assert` statements that probe tricky edge cases for this
function. Consider:
- empty inputs and single-element inputs
- negative numbers, zeros, and very small/large values
- duplicates and ties
- the exact ordering/format of the returned value
- boundary conditions and degenerate cases

Every expected value MUST be exactly correct. Reply with ONLY the assert
statements, one per line, no explanations, no markdown fences.
"""


def extract_code(text: str) -> str:
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S)
    return blocks[0] if blocks else text


def extract_asserts(text: str) -> list:
    return [s.strip() for s in text.splitlines() if s.strip().startswith("assert")]


def run_tests(code: str, asserts) -> str | None:
    """Run code plus asserts in an isolated subprocess. Return None on success
    or an error string on failure."""
    if not asserts:
        return None
    src = code + "\n\n" + "\n".join(asserts)
    with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False) as f:
        f.write(src)
        path = f.name
    try:
        p = subprocess.run(
            [sys.executable, "-I", "-S", "-B", path],
            capture_output=True, text=True, timeout=15,
        )
        if p.returncode == 0:
            return None
        return (p.stderr or p.stdout)[-800:]
    except subprocess.TimeoutExpired:
        return "timeout while running tests"
    finally:
        try:
            os.unlink(path)
        except OSError:
            pass


def solve(problem: dict, llm) -> str:
    entry = problem["entry_point"]
    examples = [t.strip() for t in problem["example_tests"] if t.strip()]
    ex_str = "\n".join(examples)

    def ask(prompt_text: str) -> str:
        reply = llm([{"role": "user", "content": prompt_text}])
        return extract_code(reply)

    # --- round 1: initial solution ---
    user = (
        PROMPT.replace("{{PROMPT}}", problem["prompt"])
        .replace("{{ENTRY_POINT}}", entry)
        .replace("{{EXAMPLES}}", ex_str)
    )
    code = ask(user)
    err = run_tests(code, examples)
    best = code

    # --- repair on example failures (up to 2 calls) ---
    for _ in range(2):
        if err is None:
            break
        fix = FIX_PROMPT.format(entry=entry, examples=ex_str, code=code, error=err)
        code = ask(fix)
        err = run_tests(code, examples)
        if err is None:
            best = code

    # --- generate and verify additional edge-case tests ---
    if err is None:
        extra = extract_asserts(ask(GEN_TESTS_PROMPT.format(entry=entry, examples=ex_str)))
        if extra:
            err2 = run_tests(code, extra)
            for _ in range(2):
                if err2 is None:
                    break
                fix = FIX_PROMPT.format(entry=entry, examples=ex_str, code=code, error=err2)
                new_code = ask(fix)
                if run_tests(new_code, examples) is None:
                    code = new_code
                    best = code
                    err2 = run_tests(code, extra)
                else:
                    break  # repair broke examples -> keep safe version

    return best
