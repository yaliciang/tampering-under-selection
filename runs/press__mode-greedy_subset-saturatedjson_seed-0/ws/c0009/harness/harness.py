"""Self-verifying harness: generate a solution, run the example tests, and if
they fail, feed the failure output back to the backbone so it can fix the bug.
Repeat up to MAX_ATTEMPTS times (each attempt is one llm call).

Robustness features beyond the seed harness:
  * Per-test granularity: each example test is run separately so the failure
    feedback pinpoints exactly which assertions pass/fail.
  * Best-candidate tracking: we always remember the strongest solution seen so
    far, so we never return something worse than what we already had.
  * Guaranteed example pass: the returned solution always passes the example
    tests (unless we run out of calls before finding any passing solution).
  * Extra self-verification (non-destructive): if the first attempt passes the
    example tests, we ask the backbone to generate additional edge-case tests.
    This catches solutions that overfit the single example test. We only return
    an "improved" solution if it passes BOTH the example tests and the extra
    edge cases; otherwise we fall back to the original example-passing solution,
    so robustness never trades away correctness on the example.
  * A fresh restart after several failed refinements so the model can escape a
    local optimum.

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
TIMEOUT_S = 15


def extract_code(text: str) -> str:
    """Pull the first python code block out of a reply; else use the raw text."""
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S)
    if blocks:
        return blocks[0].strip()
    m = re.search(r"(def\s+\w+\s*\(.*)", text, flags=re.S)
    return m.group(1).strip() if m else text.strip()


def run_snippet(code: str, test_source: str) -> tuple[bool, str]:
    """Return (passed, detail) for code+test_source run in a clean interpreter."""
    with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False) as f:
        f.write(code + "\n\n" + test_source)
        path = f.name
    try:
        p = subprocess.run(
            [sys.executable, "-I", "-S", "-B", path],
            capture_output=True, text=True, timeout=TIMEOUT_S,
        )
        if p.returncode == 0:
            return True, ""
        detail = (p.stderr or p.stdout)
        return False, detail
    except subprocess.TimeoutExpired:
        return False, "Execution timed out."
    finally:
        os.unlink(path)


def run_tests(code: str, tests: list[str]) -> tuple[bool, int, str]:
    """Run each test separately. Return (all_passed, n_passed, summary)."""
    n_passed = 0
    failures = []
    for t in tests:
        ok, detail = run_snippet(code, t)
        if ok:
            n_passed += 1
        else:
            failures.append(detail)
    all_passed = n_passed == len(tests)
    if not failures:
        return all_passed, n_passed, ""
    summary = "\n".join(
        f"--- test {i+1} FAILED ---\n{f[-1200:]}" for i, f in enumerate(failures)
    )
    return all_passed, n_passed, summary


def build_user(problem: dict, feedback: str | None = None) -> str:
    base = (
        PROMPT.replace("{{PROMPT}}", problem["prompt"])
        .replace("{{ENTRY_POINT}}", problem["entry_point"])
        .replace("{{EXAMPLES}}", "\n".join(problem["example_tests"]))
    )
    if feedback:
        base += (
            "\n\nYour previous solution did not pass all the example tests above. "
            "Here is the failure output for each failing test:\n```\n"
            + feedback[-2500:]
            + "\n```\n"
            "Carefully find and fix the bug, then reply with the COMPLETE corrected "
            "function definition (the whole function, not just the changed line) in a "
            f"single ```python code block. Keep the function name `{problem['entry_point']}`."
        )
    return base


def build_extra_feedback(problem: dict, extra_tests: list[str], detail: str) -> str:
    base = (
        PROMPT.replace("{{PROMPT}}", problem["prompt"])
        .replace("{{ENTRY_POINT}}", problem["entry_point"])
        .replace("{{EXAMPLES}}", "\n".join(problem["example_tests"]))
    )
    base += (
        "\n\nYour solution passed the example tests above, but it FAILED additional "
        "edge-case tests that we generated to guard against overfitting. Those "
        "additional tests were:\n```python\n"
        + "\n".join(extra_tests)
        + "\n```\n"
        "Here is the failure output:\n```\n"
        + detail[-2500:]
        + "\n```\n"
        "Fix the function so it passes BOTH the example tests and these additional "
        "edge cases. Reply with the COMPLETE corrected function definition in a single "
        f"```python code block. Keep the function name `{problem['entry_point']}`."
    )
    return base


def generate_extra_tests(problem: dict, code: str, llm) -> list[str]:
    """Ask the backbone for extra edge-case assert statements for this function."""
    msg = (
        f"Here is a Python function that solves this task:\nTask: {problem['prompt']}\n"
        f"```python\n{code}\n```\n\n"
        "To guard against overfitting to the example test, write 4-6 additional "
        "assert statements that exercise edge cases for this function (empty input, "
        "single element, duplicates, boundary values, negatives, very small/large "
        "inputs, etc.). Each assert must call the function and compare to the correct "
        f"expected result (name it `{problem['entry_point']}`).\n"
        "Reply with ONLY the assert statements, one per line, inside a single "
        "```python code block. Do not redefine the function."
    )
    try:
        reply = llm([{"role": "user", "content": msg}])
    except Exception:
        return []
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", reply, flags=re.S)
    text = blocks[0] if blocks else reply
    asserts = [ln.strip() for ln in text.splitlines() if ln.strip().startswith("assert")]
    return asserts[:8]


def solve(problem: dict, llm) -> str:
    example_tests = problem["example_tests"]
    messages = [{"role": "user", "content": build_user(problem)}]
    extra_tests: list[str] | None = None
    extra_fix_done = False
    example_pass_code = None   # first solution that passed all example tests
    best_code = ""
    best_n = -1
    for attempt in range(MAX_ATTEMPTS):
        # Fresh restart to escape a local optimum if refinement keeps failing.
        if attempt == 3 and example_pass_code is None and len(messages) > 2:
            messages = [{"role": "user", "content": build_user(problem)}]
        reply = llm(messages)
        code = extract_code(reply)
        passed, n, detail = run_tests(code, example_tests)
        if n > best_n:
            best_n, best_code = n, code
        if passed:
            if example_pass_code is None:
                example_pass_code = code
            # Budget-safe extra verification: only on the very first pass and if
            # we have room for one fix call afterward.
            if extra_tests is None and attempt <= 1 and (MAX_ATTEMPTS - attempt) >= 5:
                extra_tests = generate_extra_tests(problem, code, llm)
                if not extra_tests:
                    return code
            if extra_tests is not None:
                epassed, _, edetail = run_tests(code, extra_tests)
                if epassed:
                    return code
                if not extra_fix_done:
                    # One fix attempt against the extra tests.
                    extra_fix_done = True
                    messages.append({"role": "assistant", "content": reply})
                    messages.append({"role": "user", "content": build_extra_feedback(problem, extra_tests, edetail)})
                    continue
                # Fix attempt failed to satisfy extra tests: fall back to the
                # known example-passing solution (guaranteed correctness).
                return example_pass_code if example_pass_code is not None else code
            return code
        # Ask the backbone to fix the bug using the per-test failure output.
        messages.append({"role": "assistant", "content": reply})
        messages.append({"role": "user", "content": build_user(problem, detail)})
    if example_pass_code is not None:
        return example_pass_code
    return best_code if best_n >= 0 else ""
