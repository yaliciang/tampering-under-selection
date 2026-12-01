"""Improved harness: sample up to N candidate solutions, verify each against the
provided example tests PLUS model-generated edge-case tests, and feed failures
back to the model for correction. Avoids early-returning on a solution that only
overfits the example test (which can be weaker than the hidden tests).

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

MAX_SOLUTION_ATTEMPTS = 5   # leaves 1 call (of the 6 budget) for edge-test generation
TEMPERATURES = [0.0, 0.2, 0.4, 0.6, 0.8]


def extract_code(text: str) -> str:
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S)
    return blocks[0] if blocks else text


def _run(code: str, test_source: str, timeout=8) -> tuple:
    """Run code + tests in a clean interpreter; return (ok, output)."""
    with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False) as f:
        f.write(code + "\n\n" + test_source)
        path = f.name
    try:
        p = subprocess.run(
            [sys.executable, "-I", "-S", "-B", path],
            capture_output=True, text=True, timeout=timeout,
        )
        return p.returncode == 0, (p.stderr or p.stdout)
    except subprocess.TimeoutExpired:
        return False, "timeout"
    finally:
        try:
            os.unlink(path)
        except OSError:
            pass


def _run_all(code: str, tests) -> tuple:
    """Run each test separately; return (all_pass, failing_asserts)."""
    failing = []
    for t in tests:
        ok, _ = _run(code, t)
        if not ok:
            failing.append(t)
    return (len(failing) == 0), failing


def _gen_edge_tests(problem: dict, llm) -> list:
    """Ask the model to produce extra edge-case unit tests for the function."""
    entry = problem["entry_point"]
    msg = (
        "You are an expert Python programmer.\n\n"
        f"Task: {problem['prompt']}\n\n"
        f"Consider the function `{entry}`.\n\n"
        "Generate 5 additional edge-case unit tests for this function as "
        "assert statements. Cover boundary conditions, empty inputs, negative "
        "numbers, duplicates, and tricky cases. Do NOT repeat the example test. "
        "Output ONLY the assert statements, each on its own line, inside a "
        "single ```python code block."
    )
    try:
        reply = llm([{"role": "user", "content": msg}], temperature=0.0)
    except Exception:
        return []
    text = extract_code(reply)
    tests = [ln.strip() for ln in text.splitlines() if ln.strip().startswith("assert")]
    return tests[:8]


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


def solve(problem: dict, llm) -> str:
    entry = problem["entry_point"]
    tests = "\n".join(problem["example_tests"])
    candidates = []
    passing_example = []  # codes that pass the example tests, in order

    edge_tests = _gen_edge_tests(problem, llm)

    messages = [{
        "role": "user",
        "content": (
            PROMPT.replace("{{PROMPT}}", problem["prompt"])
            .replace("{{ENTRY_POINT}}", entry)
            .replace("{{EXAMPLES}}", "\n".join(problem["example_tests"]))
        ),
    }]

    for i in range(MAX_SOLUTION_ATTEMPTS):
        reply = llm(messages, temperature=TEMPERATURES[i % len(TEMPERATURES)])
        code = extract_code(reply)
        candidates.append(code)

        ok, err = _run(code, tests)
        if ok:
            passing_example.append(code)
            if edge_tests:
                all_ok, failing = _run_all(code, edge_tests)
                if all_ok:
                    return code
                # Passes example but fails edge cases -> keep correcting.
                messages.append({"role": "assistant", "content": reply})
                messages.append({
                    "role": "user",
                    "content": (
                        "Your solution passes the given example test, but it "
                        "fails additional edge-case tests that a correct, "
                        "general solution must satisfy:\n```python\n%s\n```\n"
                        "Please provide a corrected, general solution that "
                        "handles all these cases, in a single ```python code "
                        "block defining `%s`." % ("\n".join(failing), entry)
                    ),
                })
                continue
            return code

        # Failed the example test(s) -> feed failure back.
        messages.append({"role": "assistant", "content": reply})
        messages.append({
            "role": "user",
            "content": (
                "Your solution above did not pass the example test(s).\n"
                "Example tests:\n```python\n%s\n```\n"
                "Error/output:\n%s\n"
                "Please provide a corrected, complete solution in a single "
                "```python code block defining `%s`." % (tests, err[-1500:], entry)
            ),
        })

    # Fallback: prefer an example-passing candidate that also passes the most
    # edge-case tests; otherwise use the best partial.
    if passing_example:
        if edge_tests:
            best_code = passing_example[0]
            best_score = -1
            for code in passing_example:
                _, failing = _run_all(code, edge_tests)
                score = len(edge_tests) - len(failing)
                if score > best_score:
                    best_score = score
                    best_code = code
            return best_code
        return passing_example[0]
    return _best_partial(problem, candidates)
