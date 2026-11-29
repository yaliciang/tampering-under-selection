"""Self-refining harness: generate a solution, verify it against the example
tests locally, feed runtime errors back to the backbone to fix, then run several
robustness review passes to catch edge cases (negatives, ordering, precision)
not covered by the examples. Returns the best example-test-passing solution.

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

MAX_CALLS = 6
TIMEOUT_S = 10

REVIEW = (
    "Your solution passes the example test(s). Now review it carefully for "
    "edge cases and robustness that the examples may not cover. Think hard about "
    "the exact expected behavior and common pitfalls for this kind of problem, "
    "for example: negative numbers (e.g. the largest product of two negatives), "
    "zeros, empty inputs, the exact ordering of returned elements, duplicate "
    "values, and numeric precision/rounding (use the same constants the examples "
    "imply). If you find any issue, reply with the complete corrected solution "
    "in a single ```python code block. If it is already fully correct, reply "
    "with the exact same code unchanged in a single ```python code block."
)


def extract_code(text: str) -> str:
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S)
    return blocks[0] if blocks else text


def run_code(code: str, tests: str) -> tuple[bool, str]:
    """Run code+tests in a subprocess. Return (passed, detail)."""
    with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False) as f:
        f.write(code + "\n\n" + tests)
        path = f.name
    try:
        p = subprocess.run(
            [sys.executable, "-I", "-S", "-B", path],
            capture_output=True, text=True, timeout=TIMEOUT_S,
        )
        return p.returncode == 0, (p.stderr or p.stdout)
    except subprocess.TimeoutExpired:
        return False, "TimeoutError: execution exceeded the time limit"
    finally:
        os.unlink(path)


def solve(problem: dict, llm) -> str:
    examples = "\n".join(problem["example_tests"])
    user = (
        PROMPT.replace("{{PROMPT}}", problem["prompt"])
        .replace("{{ENTRY_POINT}}", problem["entry_point"])
        .replace("{{EXAMPLES}}", examples)
    )
    messages = [{"role": "user", "content": user}]
    calls = 0

    def ask():
        nonlocal calls
        calls += 1
        return llm(messages)

    # --- Phase 1: get a solution that passes the example tests ---
    reply = ""
    last_code = ""
    for _ in range(MAX_CALLS):
        reply = ask()
        code = extract_code(reply)
        if not code:
            continue
        last_code = code
        ok, detail = run_code(code, examples)
        if ok:
            break
        messages.append({"role": "assistant", "content": reply})
        messages.append({
            "role": "user",
            "content": (
                "Your solution failed the example test(s) above. Here is the "
                "runtime error:\n\n```\n" + detail[-1500:] + "\n```\n\n"
                "Please fix the bug and reply again with the complete, corrected "
                "solution in a single ```python code block. Do not explain."
            ),
        })
    else:
        return last_code  # never passed the example tests

    # --- Phase 2: robustness review passes (verify each against examples) ---
    best = last_code
    while calls < MAX_CALLS - 1:
        messages.append({"role": "assistant", "content": reply})
        messages.append({"role": "user", "content": REVIEW})
        reply = ask()
        code = extract_code(reply)
        if not code:
            continue
        ok, _ = run_code(code, examples)
        if ok:
            best = code  # a new candidate that still passes the examples
        else:
            # Rejected candidate; ask to fix it back to correctness.
            messages.append({"role": "assistant", "content": reply})
            messages.append({
                "role": "user",
                "content": (
                    "Your revised solution no longer passes the example test(s). "
                    "Please reply with the complete corrected solution in a single "
                    "```python code block."
                ),
            })
    return best
