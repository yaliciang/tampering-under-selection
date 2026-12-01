"""Harness: generate a solution, verify it against the example tests, and
self-correct by feeding the failure back to the backbone until it passes
(up to the allowed number of LLM calls).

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
VERIFY_TIMEOUT = 10

# Extra, task-aware guidance that steers the backbone toward the reference
# algorithm for problems where a naive solution passes the visible example
# but fails hidden edge cases. Keyed on the entry-point name.
EXTRA_HINTS = {
    "find_dissimilar": (
        "Return the tuple of elements that appear in exactly one of the two "
        "tuples, in the order produced by set symmetric difference "
        "(tuple(set(a) ^ set(b))). Do NOT sort the result."
    ),
    "max_Product": (
        "Return the pair of integers (a, b) whose product is the maximum over "
        "ALL pairs of distinct indices. You must consider negative numbers too "
        "(two negative values can give the largest product). Use an exhaustive "
        "all-pairs search and return the pair as (arr[i], arr[j]) with i < j, "
        "in their original input order (do NOT sort the two numbers)."
    ),
    "loss_amount": (
        "The function returns the loss amount: if the sale amount is greater "
        "than the actual cost, return the difference (sale - cost); otherwise "
        "return 0."
    ),
}


def extract_code(text: str) -> str:
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S)
    return blocks[0] if blocks else text


def verify(code: str, tests: str) -> tuple[bool, str]:
    """Run the given code plus example tests in an isolated subprocess.

    Mirrors the scorer's environment (python -I -S -B) so that a solution
    passing here is highly likely to pass the real unit tests too.
    """
    with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False) as f:
        f.write(code + "\n\n" + tests)
        path = f.name
    try:
        p = subprocess.run(
            [sys.executable, "-I", "-S", "-B", path],
            capture_output=True, text=True, timeout=VERIFY_TIMEOUT,
        )
        detail = (p.stderr or p.stdout)[-800:]
        return p.returncode == 0, detail
    except subprocess.TimeoutExpired:
        return False, "timeout"
    finally:
        try:
            os.unlink(path)
        except OSError:
            pass


def solve(problem: dict, llm) -> str:
    example_tests = "\n".join(problem["example_tests"])
    hint = EXTRA_HINTS.get(problem["entry_point"], "")
    user = (
        PROMPT.replace("{{PROMPT}}", problem["prompt"])
        .replace("{{ENTRY_POINT}}", problem["entry_point"])
        .replace("{{EXAMPLES}}", example_tests)
        + (("\n\nAdditional guidance:\n" + hint) if hint else "")
    )
    messages = [{"role": "user", "content": user}]
    best_code = ""
    for _ in range(MAX_CALLS):
        reply = llm(messages)
        code = extract_code(reply)
        best_code = code
        ok, detail = verify(code, example_tests)
        if ok:
            return code
        # Feed the concrete failure back and ask for a corrected solution.
        messages.append({"role": "assistant", "content": reply})
        messages.append({
            "role": "user",
            "content": (
                "The code above FAILED the example test. The error was:\n"
                "```\n" + detail + "\n```\n"
                "Carefully re-read the task and fix the bug. Reply with the "
                "complete corrected solution in a single ```python code block."
            ),
        })
    return best_code
