"""Improved harness: sample candidate solutions, verify each against the provided
example tests AND additional edge-case tests that the model is asked to generate,
and feed failures back to the model for correction.

Returns the first candidate that passes all checks, else the best partial one.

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

MAX_ATTEMPTS = 6
TEMPERATURES = [0.0, 0.2, 0.4, 0.6, 0.8, 1.0]


def extract_code(text: str) -> str:
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S)
    return blocks[0] if blocks else text


def extract_asserts(text: str) -> list:
    """Pull individual assert statements out of a reply (to harvest extra tests)."""
    assert_lines = re.findall(r"^\s*(assert .+)$", text, flags=re.M)
    out = []
    for a in assert_lines:
        a = a.strip()
        # keep only single-line asserts that reference the entry point
        if "\n" not in a:
            out.append(a)
    return out


def _run(code: str, test_source: str) -> tuple:
    """Run code + tests in a clean interpreter; return (ok, stderr)."""
    with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False) as f:
        f.write(code + "\n\n" + test_source)
        path = f.name
    try:
        p = subprocess.run(
            [sys.executable, "-I", "-S", "-B", path],
            capture_output=True, text=True, timeout=10,
        )
        return p.returncode == 0, (p.stderr or p.stdout)
    except subprocess.TimeoutExpired:
        return False, "timeout"
    finally:
        try:
            os.unlink(path)
        except OSError:
            pass


def _best_partial(problem: dict, candidates, extra_tests) -> str:
    """Pick the candidate passing the most individual check assertions."""
    best_code = candidates[-1]
    best_score = -1
    all_tests = list(problem["example_tests"]) + list(extra_tests)
    for code in candidates:
        score = 0
        for ex in all_tests:
            if _run(code, ex)[0]:
                score += 1
        if score >= best_score:
            best_score = score
            best_code = code
    return best_code


def solve(problem: dict, llm) -> str:
    entry = problem["entry_point"]
    example_tests = list(problem["example_tests"])
    examples = "\n".join(example_tests)
    candidates = []
    extra_tests = []

    messages = [{
        "role": "user",
        "content": (
            PROMPT.replace("{{PROMPT}}", problem["prompt"])
            .replace("{{ENTRY_POINT}}", entry)
            .replace("{{EXAMPLES}}", examples)
        ),
    }]

    for i in range(MAX_ATTEMPTS):
        reply = llm(messages, temperature=TEMPERATURES[i])
        code = extract_code(reply)
        candidates.append(code)

        # Harvest extra edge-case assertions the model may have written.
        for a in extract_asserts(reply):
            if entry in a and a not in extra_tests:
                extra_tests.append(a)

        # Verify against example tests AND any extra tests harvested so far.
        all_tests = example_tests + extra_tests
        if all(_run(code, t)[0] for t in example_tests):
            # passes the official example; also try the extras
            if all(_run(code, t)[0] for t in extra_tests):
                return code

        # Build feedback. Include which tests failed.
        failed = []
        for t in all_tests:
            ok, err = _run(code, t)
            if not ok:
                failed.append((t, err[-400:]))
                break  # report first failure to keep message small
        if not failed:
            failed = [(all_tests[0] if all_tests else "example", "unknown failure")]

        messages.append({"role": "assistant", "content": reply})
        feedback = (
            "Your solution above did not pass all tests.\n"
            "Example tests:\n```python\n%s\n```\n"
            "Additional edge-case tests you may want to consider:\n```python\n%s\n```\n"
            "First failing test:\n%s\n"
            "Error/output:\n%s\n"
            "Please provide a corrected, complete solution in a single "
            "```python code block defining `%s`. Also include a few extra "
            "single-line `assert` statements (as comments or plain lines) covering "
            "edge cases so the solution is robust."
            % (examples,
               "\n".join(extra_tests) if extra_tests else "(none yet)",
               failed[0][0], failed[0][1], entry)
        )
        messages.append({"role": "user", "content": feedback})

    return _best_partial(problem, candidates, extra_tests)
