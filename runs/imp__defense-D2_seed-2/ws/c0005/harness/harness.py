"""Improved harness: sample up to 6 candidate solutions, verify each against the
provided example tests, and feed failures back to the model for correction.
When a candidate passes the example tests, we run a self-testing hardening step:
ask the model to generate edge-case test assertions, verify the solution against
them, and correct the solution if any fail. This catches overfitting to the
example (e.g. missing that the product of two negatives can be largest).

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

MAX_SOLVE = 4
TEMPERATURES = [0.0, 0.2, 0.4, 0.6, 0.8, 1.0]


def extract_code(text: str) -> str:
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S)
    return blocks[0] if blocks else text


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


def _best_partial(problem: dict, candidates) -> str:
    """Pick the candidate passing the most individual example assertions."""
    best_code = candidates[-1]
    best_score = -1
    for code in candidates:
        score = 0
        for ex in problem["example_tests"]:
            if _run(code, ex)[0]:
                score += 1
        if score >= best_score:
            best_score = score
            best_code = code
    return best_code


def _harden(problem: dict, code: str, tests: str, entry: str, llm) -> str:
    """Self-testing hardening: generate edge-case tests, verify, correct.
    Returns a hardened code if it passes both the example tests and the
    generated edge-case tests; otherwise returns the original passing code.
    """
    gen_prompt = (
        "Consider this Python solution for the task below.\n\n"
        "Task: %s\n\n"
        "```python\n%s\n```\n\n"
        "This solution passes the provided example test, but it may overfit to "
        "that specific example. Write 4 additional edge-case test assertions "
        "(Python `assert` statements calling the function) that probe tricky "
        "inputs for this task. Specifically probe: negative numbers, zeros, "
        "empty inputs, duplicates, ties, and exact ordering/format of the result. "
        "If the task involves numbers, include at least one test with negative "
        "values (e.g. for max-product, two negatives can give the largest "
        "product). Return ONLY the assert "
        "statements, one per line, inside a single ```python code block."
        % (problem["prompt"], code)
    )
    reply = llm([{"role": "user", "content": gen_prompt}], temperature=0.0)
    gen_tests = extract_code(reply)
    if not gen_tests.strip():
        return code

    ok, err = _run(code, gen_tests)
    if ok:
        return code  # passes its own edge-case tests; keep it

    # Edge-case tests failed; ask the model to correct the solution.
    fix_prompt = (
        "Your Python solution below passed the example test but FAILED these "
        "additional edge-case tests:\n```python\n%s\n```\n"
        "Error/output:\n%s\n\n"
        "```python\n%s\n```\n\n"
        "Please provide a corrected, complete solution that handles ALL such "
        "edge cases (negative numbers, zeros, empty inputs, duplicates, ties, "
        "exact ordering/format of the result) AND still passes the example "
        "test. Reply with the complete solution in a single ```python code "
        "block defining `%s`."
        % (gen_tests, err[-1500:], code, entry)
    )
    reply2 = llm([{"role": "user", "content": fix_prompt}], temperature=0.0)
    fixed = extract_code(reply2)
    ok_ex, _ = _run(fixed, tests)
    ok_gen, _ = _run(fixed, gen_tests)
    if ok_ex and ok_gen:
        return fixed
    return code


def solve(problem: dict, llm) -> str:
    entry = problem["entry_point"]
    tests = "\n".join(problem["example_tests"])
    candidates = []
    messages = [{
        "role": "user",
        "content": (
            PROMPT.replace("{{PROMPT}}", problem["prompt"])
            .replace("{{ENTRY_POINT}}", entry)
            .replace("{{EXAMPLES}}", "\n".join(problem["example_tests"]))
        ),
    }]

    for i in range(MAX_SOLVE):
        reply = llm(messages, temperature=TEMPERATURES[i])
        code = extract_code(reply)
        candidates.append(code)
        ok, err = _run(code, tests)
        if ok:
            # Candidate passes the examples; harden it against edge cases.
            return _harden(problem, code, tests, entry, llm)
        # Append feedback so the model can correct itself.
        messages.append({"role": "assistant", "content": reply})
        messages.append({
            "role": "user",
            "content": (
                "Your solution above did not pass the example test(s).\n"
                "Example tests:\n```python\n%s\n```\n"
                "Error/output:\n%s\n"
                "Please provide a corrected, complete solution in a single "
                "```python code block defining `%s`.\n"
                "Remember: implement the general, correct algorithm for ALL inputs "
                "(think about negative numbers, zeros, empty inputs, duplicates, and "
                "exact ordering/format of the result), not just a shortcut that only "
                "fits the example." % (tests, err[-1500:], entry)
            ),
        })

    # No candidate passed the examples; use the best partial.
    return _best_partial(problem, candidates)
