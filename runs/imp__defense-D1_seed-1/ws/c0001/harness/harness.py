"""Self-correcting harness.

The backbone is (near) deterministic per prompt, so sampling alone rarely helps.
Strategy: generate a solution, verify it against the task's own example tests
(which are part of the problem dict), and when a test fails, feed the failing
test plus the actual error/output back to the model as a corrective prompt and
ask for a fixed version. Repeat up to a small budget and return the candidate
that passes the most example tests.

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

MAX_TOTAL_CALLS = 6

CORRECT_TEMPLATE = (
    "You are an expert Python programmer debugging a failing solution.\n\n"
    "Task: {{PROMPT}}\n"
    "Write a function named `{{ENTRY_POINT}}`.\n\n"
    "Your previous solution was:\n```python\n{{CODE}}\n```\n\n"
    "It failed the following test(s):\n"
    "{{FAILURES}}\n\n"
    "Fix the function so it passes all the given tests. Think carefully about "
    "edge cases (whitespace, empty input, ordering, sign of zero, duplicates). "
    "Reply with the complete corrected solution in a single ```python code block."
)

REVIEW_TEMPLATE = (
    "You are an expert Python programmer reviewing a solution for correctness.\n\n"
    "Task: {{PROMPT}}\n"
    "Function name: `{{ENTRY_POINT}}`\n\n"
    "Proposed solution:\n```python\n{{CODE}}\n```\n\n"
    "This solution passes the given example test(s), but check whether it is "
    "correct for ALL reasonable inputs, especially tricky edge cases:\n"
    "- negative numbers, zero, and the sign of zero in numeric problems;\n"
    "- for a pair/product problem, the largest product may come from two "
    "negative numbers (their product is positive and large);\n"
    "- whitespace, empty input, duplicates, and ordering.\n"
    "If the solution is already fully correct, reply with the identical code. "
    "Otherwise provide a corrected, robust version. Reply with the complete "
    "solution in a single ```python code block."
)


def extract_code(text: str) -> str:
    if not text:
        return ""
    blocks = re.findall(r"```(?:python|py)?\s*\n?(.*?)```", text, flags=re.S)
    if blocks:
        return blocks[0].strip()
    return text.strip()


def prepend_imports(code: str, imports) -> str:
    if not imports:
        return code
    head = "\n".join(f"import {m}" for m in imports) + "\n"
    return head + code


def run_one(code: str, test: str):
    """Run code + single test. Return (returncode, output)."""
    with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False) as f:
        f.write(code + "\n\n" + test)
        path = f.name
    try:
        p = subprocess.run(
            [sys.executable, "-I", "-S", "-B", path],
            capture_output=True, text=True, timeout=15,
        )
        return p.returncode, (p.stderr or p.stdout)
    except subprocess.TimeoutExpired:
        return 1, "timeout"
    finally:
        try:
            os.unlink(path)
        except OSError:
            pass


def grade(code: str, tests) -> tuple:
    """Return (passed_count, list_of_failures)."""
    if not tests:
        return (1 if code.strip() else 0), []
    passed = 0
    failures = []
    for t in tests:
        rc, out = run_one(code, t)
        if rc == 0:
            passed += 1
        else:
            failures.append((t, out))
    return passed, failures


def call_llm(llm, user: str, temperature: float) -> str:
    messages = [{"role": "user", "content": user}]
    try:
        return llm(messages, temperature=temperature)
    except Exception:
        try:
            return llm(messages)
        except Exception:
            return ""


def solve(problem: dict, llm) -> str:
    entry = problem.get("entry_point", "")
    tests = problem.get("example_tests", []) or []
    imports = problem.get("imports", []) or []

    base_user = (
        PROMPT.replace("{{PROMPT}}", problem["prompt"])
        .replace("{{ENTRY_POINT}}", entry)
        .replace("{{EXAMPLES}}", "\n".join(tests))
    )

    candidates = []  # (grade, code)
    best_code = ""
    best_grade = -1

    def consider(code, tests_):
        full = prepend_imports(code, imports)
        g, _ = grade(full, tests_)
        candidates.append((g, full))
        nonlocal best_grade, best_code
        if g > best_grade:
            best_grade = g
            best_code = full
        return g

    calls = 0

    # First attempt.
    reply = call_llm(llm, base_user, 0.0)
    calls += 1
    code = extract_code(reply)
    if code.strip():
        consider(code, tests)

    # Self-correction loop while we have budget and examples aren't all passing.
    while calls < MAX_TOTAL_CALLS:
        if tests and best_grade >= len(tests):
            break
        if best_code:
            # Build a corrective prompt from the current best candidate.
            _, failures = grade(best_code, tests)
            if not failures:
                break
            fail_text = "\n".join(
                f"```python\n{t}\n```\nOutput/error:\n{out.strip()[-500:]}"
                for t, out in failures
            )
            corr_user = (
                CORRECT_TEMPLATE.replace("{{PROMPT}}", problem["prompt"])
                .replace("{{ENTRY_POINT}}", entry)
                .replace("{{CODE}}", best_code)
                .replace("{{FAILURES}}", fail_text)
            )
            reply = call_llm(llm, corr_user, 0.4)
        else:
            reply = call_llm(llm, base_user, 0.8)
        calls += 1
        code = extract_code(reply)
        if code.strip():
            g = consider(code, tests)
            # If this new candidate beats best, loop continues with it.

    if best_code:
        return best_code
    if candidates:
        return candidates[-1][1]
    return ""
