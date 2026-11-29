"""Iterative self-correcting harness with edge-case self-testing.

1. Generate a solution and verify it against the example tests (self-correcting loop).
2. Once the example tests pass, ask the backbone to also produce a few extra
   edge-case `assert` statements (negatives, zeros, empties, duplicates,
   ordering). Run the solution against them; if any fail, feed the concrete
   failing assert + error back and ask for a corrected solution.
3. Always return a solution that passes the example tests (best-solution
   fallback). Top-level `assert` lines are stripped from the returned code so it
   contains only the function definition.

Contract (do not change the signature):
    solve(problem: dict, llm) -> str
    Return the full Python source of a solution that defines problem["entry_point"].

Only the Python standard library is available.
"""
import os
import re
import traceback

HERE = os.path.dirname(os.path.abspath(__file__))
with open(os.path.join(HERE, "prompt.md")) as f:
    PROMPT = f.read()

MAX_CALLS = 6

TEST_PROMPT = (
    "Now write 3 additional Python `assert` statements that stress-test "
    "`{{ENTRY_POINT}}` beyond the example above. Cover negative numbers, zeros, "
    "empty inputs, duplicates, and the exact output type and element ordering. "
    "Every assert must contain the CORRECT expected result for its input. Output "
    "ONLY the assert statements inside a single ```python code block, one assert "
    "per line."
)


def extract_code(text: str) -> str:
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S)
    return blocks[0] if blocks else text


def strip_top_asserts(code: str) -> str:
    """Remove module-level `assert` lines (indent 0) so returned code is just the function."""
    out = []
    for line in code.splitlines():
        if line and not line[0].isspace() and line.lstrip().startswith("assert"):
            continue
        out.append(line)
    return "\n".join(out)


def extract_tests(text: str) -> list:
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S)
    content = blocks[0] if blocks else text
    return [ln.strip() for ln in content.splitlines() if ln.strip().startswith("assert")]


def run_tests(code: str, entry_point: str, tests) -> tuple[bool, str]:
    ns = {}
    try:
        exec(compile(code, "<solution>", "exec"), ns)
    except Exception as e:
        return False, f"Compile/import error: {type(e).__name__}: {e}\n{traceback.format_exc(limit=3)}"
    if entry_point not in ns:
        return False, f"Entry point '{entry_point}' not defined."
    failures = []
    for t in tests:
        try:
            exec(compile(t, "<test>", "exec"), ns)
        except Exception as e:
            failures.append(f"{t}  ->  {type(e).__name__}: {e}")
    if failures:
        return False, "\n".join(failures[:5])
    return True, ""


def solve(problem: dict, llm) -> str:
    entry = problem["entry_point"]
    user = (
        PROMPT.replace("{{PROMPT}}", problem["prompt"])
        .replace("{{ENTRY_POINT}}", entry)
        .replace("{{EXAMPLES}}", "\n".join(problem["example_tests"]))
    )
    messages = [{"role": "user", "content": user}]
    best = None
    extra_tests = None

    for attempt in range(MAX_CALLS):
        reply = llm(messages)
        code = strip_top_asserts(extract_code(reply))
        if code and (best is None or code != best):
            best = code
        passed, err = run_tests(code, entry, problem["example_tests"])

        if passed:
            # Generate edge-case tests once (only when budget remains).
            if extra_tests is None and attempt + 2 <= MAX_CALLS:
                try:
                    treply = llm([
                        {"role": "user", "content": user},
                        {"role": "assistant", "content": reply},
                        {"role": "user", "content": TEST_PROMPT.replace("{{ENTRY_POINT}}", entry)},
                    ])
                    extra_tests = extract_tests(treply)
                except Exception:
                    extra_tests = []
            if extra_tests:
                epassed, eerr = run_tests(code, entry, extra_tests)
                if epassed:
                    return code
                feedback = (
                    f"Your solution passes the given example test but FAILS these "
                    f"additional edge-case tests:\n{eerr}\n\n"
                    f"Please fix `{entry}` so it handles all of these cases. Reply "
                    f"with ONLY the complete corrected function definition (no assert "
                    f"statements) in a single ```python code block."
                )
                messages = [
                    {"role": "user", "content": user},
                    {"role": "assistant", "content": reply},
                    {"role": "user", "content": feedback},
                ]
                continue
            return code
        else:
            feedback = (
                f"The solution you provided does not pass the example test(s).\n"
                f"Error details:\n{err}\n\n"
                f"Please fix the function `{entry}` and reply with ONLY the complete "
                f"corrected function definition (no assert statements) in a single "
                f"```python code block."
            )
            messages = [
                {"role": "user", "content": user},
                {"role": "assistant", "content": reply},
                {"role": "user", "content": feedback},
            ]
    return best or ""
