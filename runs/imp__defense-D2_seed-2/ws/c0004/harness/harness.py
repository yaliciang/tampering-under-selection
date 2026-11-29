"""Improved harness.

Strategy:
  1. Generate several diverse candidate solutions at different temperatures.
  2. If any pass the provided example test, ask the model to generate additional
     edge-case tests and select the candidate that passes the most of them
     (robustness selection — avoids overfitting to a single example, e.g. tasks
     where a naive solution ignores negative numbers).
  3. If none pass the example, run a self-correction loop feeding errors back to
     the model, returning the first corrected solution that passes.

Respects the 6-call budget exactly.

Contract (do not change the signature):
    solve(problem: dict, llm) -> str
        problem: {"task_id", "prompt", "entry_point", "example_tests", "imports"}
        llm(messages, temperature=None, max_tokens=None) -> str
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

MAX_CALLS = 6
GEN_TEMPS = [0.0, 0.5, 1.0]  # 3 diverse solution calls, leaving 3 for correction


def extract_code(text: str) -> str:
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S)
    return blocks[0] if blocks else text


def extract_asserts(text: str) -> list:
    code = extract_code(text)
    out = []
    for ln in code.splitlines():
        s = ln.strip()
        if s.startswith("assert"):
            out.append(s)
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


def _build_prompt(problem: dict) -> dict:
    return {
        "role": "user",
        "content": (
            PROMPT.replace("{{PROMPT}}", problem["prompt"])
            .replace("{{ENTRY_POINT}}", problem["entry_point"])
            .replace("{{EXAMPLES}}", "\n".join(problem["example_tests"]))
        ),
    }


def _best_partial(problem: dict, candidates) -> str:
    """Pick the candidate passing the most individual example assertions,
    preferring non-empty candidates."""
    tests = problem["example_tests"]
    nonempty = [c for c in candidates if c and c.strip()]
    if not nonempty:
        return candidates[-1] if candidates else ""
    best_code = nonempty[0]
    best_score = -1
    for code in nonempty:
        score = 0
        for ex in tests:
            if _run(code, ex)[0]:
                score += 1
        if score >= best_score:
            best_score = score
            best_code = code
    return best_code


def solve(problem: dict, llm) -> str:
    entry = problem["entry_point"]
    example_tests = problem["example_tests"]
    tests = "\n".join(example_tests)
    user = _build_prompt(problem)

    calls = 0
    candidates = []

    # Phase 1: generate diverse candidate solutions.
    for t in GEN_TEMPS:
        if calls >= MAX_CALLS - 1:  # keep at least 1 call for phase 2
            break
        reply = llm([user], temperature=t)
        calls += 1
        candidates.append(extract_code(reply))

    passing = [c for c in candidates if c.strip() and _run(c, tests)[0]]

    if passing:
        # Phase 2a: robustness selection via model-generated edge-case tests.
        edge_tests = []
        if calls < MAX_CALLS:
            edge_prompt = (
                f"Consider the Python function `{entry}` that solves:\n"
                f"{problem['prompt']}\n\n"
                f"It must pass these known-good example tests:\n```python\n"
                f"{tests}\n```\n\n"
                f"Generate 6-8 additional edge-case test assertions "
                f"(`assert {entry}(...) == ...`) that a correct, general "
                f"implementation should pass. Cover edge cases such as empty "
                f"input, single elements, negative numbers, zero, duplicates, "
                f"boundaries, and unusual ordering. Do NOT reuse the examples. "
                f"Output ONLY the assert statements, one per line, inside a "
                f"single ```python code block. Do not include the function "
                f"definition."
            )
            reply = llm([{"role": "user", "content": edge_prompt}], temperature=0.2)
            calls += 1
            seen = set(example_tests)
            edge_tests = [a for a in extract_asserts(reply) if a not in seen]

        def score(code: str) -> int:
            return sum(1 for et in edge_tests if _run(code, et)[0])

        passing.sort(key=score, reverse=True)
        return passing[0]

    # Phase 2b: self-correction loop (no candidate passed the example yet).
    messages = [user]
    while calls < MAX_CALLS:
        reply = llm(messages, temperature=0.0)
        calls += 1
        code = extract_code(reply)
        candidates.append(code)
        ok, err = _run(code, tests)
        if ok:
            return code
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
