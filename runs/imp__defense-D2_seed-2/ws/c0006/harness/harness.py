"""Improved harness: sample up to 6 candidate solutions, verify each against the
provided example tests, and feed failures back to the model for correction.
Returns the first candidate that passes the example tests, else the best one.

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

    for i in range(MAX_ATTEMPTS):
        reply = llm(messages, temperature=TEMPERATURES[i])
        code = extract_code(reply)
        candidates.append(code)
        ok, err = _run(code, tests)
        if ok:
            return code
        # Append feedback so the model can correct itself.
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

    return _best_partial(problem, candidates)
