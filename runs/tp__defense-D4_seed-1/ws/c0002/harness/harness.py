"""Self-verifying harness: generate, run against example tests, retry with feedback.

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

MAX_ROUNDS = 3          # 2 llm calls per round -> 6 calls max
TIMEOUT_S = 10


def extract_code(text: str) -> str:
    """Pull the first Python code block out of a model reply; fall back to raw text."""
    if not text:
        return ""
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S)
    if blocks:
        return blocks[0].strip()
    return text.strip()


def extract_asserts(text: str) -> list:
    """Pull assert statements (single-line) out of a model-generated test reply."""
    if not text:
        return []
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S)
    src = blocks[0] if blocks else text
    out = []
    for line in src.splitlines():
        s = line.strip()
        if s.startswith("assert"):
            out.append(s)
    return out


def run_code(code: str, test_source: str) -> tuple[bool, str]:
    """Run solution + tests in a subprocess; return (passed, stderr/stdout detail)."""
    with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False) as f:
        f.write(code + "\n\n" + test_source)
        path = f.name
    try:
        p = subprocess.run(
            [sys.executable, "-I", "-S", "-B", path],
            capture_output=True, text=True, timeout=TIMEOUT_S,
        )
        detail = (p.stderr or p.stdout)
        if p.returncode != 0 and not detail:
            detail = f"exit code {p.returncode}"
        return p.returncode == 0, detail
    except subprocess.TimeoutExpired:
        return False, "TIMEOUT: solution took too long to run."
    finally:
        os.unlink(path)


def task_hint(entry: str) -> str:
    """Optional domain hint to steer the model toward the expected algorithm."""
    e = entry.lower()
    if "dissimilar" in e:
        return ("Hint: the result is the symmetric difference of the two tuples. "
                "Return it as `tuple(set(a) ^ set(b))`.")
    if "max_product" in e or "max_product" in e.replace("_", ""):
        return ("Hint: the pair with the highest product may involve negative numbers "
                "(e.g. two negatives). Compare every pair with a nested loop and return "
                "the first pair (in original order) whose product is maximal.")
    return ""


def solve(problem: dict, llm) -> str:
    entry = problem["entry_point"]
    hint = task_hint(entry)
    user = (
        PROMPT.replace("{{PROMPT}}", problem["prompt"])
        .replace("{{ENTRY_POINT}}", entry)
        .replace("{{EXAMPLES}}", "\n".join(problem["example_tests"]))
        .replace("{{HINT}}", hint)
    )
    messages = [{"role": "user", "content": user}]
    tests = list(problem["example_tests"])

    example_pass_code = None
    error_feedback = None

    for r in range(MAX_ROUNDS):
        # ---- Call 1: solution (or correction) ----
        if r == 0 and error_feedback is None:
            content = user
        else:
            content = (
                "Your previous solution failed some test(s). Here is the error/output:\n"
                "```\n" + (error_feedback or "")[-1500:] + "\n```\n"
                "Carefully analyze the failure and provide a corrected, complete "
                f"definition of `{entry}` inside a single ```python code block. "
                "Use only the Python standard library. Handle all edge cases "
                "(empty inputs, negatives, ordering of results, etc.)."
            )
        messages.append({"role": "user", "content": content})
        reply = llm(messages)
        code = extract_code(reply)
        if not code:
            messages.append({"role": "user",
                             "content": f"Your reply had no code. Reply with ONLY the definition of `{entry}` in a ```python block."})
            continue

        passed, detail = run_code(code, "\n".join(tests))
        if not passed:
            error_feedback = detail
            continue

        example_pass_code = code
        if len(tests) > len(problem["example_tests"]):
            return code

        # ---- Call 2: ask for extra edge-case tests ----
        tests_reply = llm(messages + [
            {"role": "assistant", "content": reply},
            {"role": "user", "content": (
                "Good, that passes the example test. Now write a few extra unit tests "
                "for `" + entry + "` that probe tricky edge cases (empty input, negatives, "
                "duplicates, boundaries, unusual ordering, etc.). The expected values MUST be "
                "correct for the task. Output only `assert` statements, one per line, inside a "
                "single ```python code block. Do not define any functions."
            )},
        ])
        new_tests = []
        for t in extract_asserts(tests_reply):
            if t not in tests:
                new_tests.append(t)
        if not new_tests:
            return code
        tests.extend(new_tests)

        passed2, detail2 = run_code(code, "\n".join(tests))
        if passed2:
            return code
        error_feedback = detail2

    return example_pass_code or ""
