"""Harness: generate a solution, verify it against the example tests, and
push the model to cover hidden edge cases before accepting.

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
MAX_REVIEWS = 2

EDGE_REVIEW = (
    "Your solution passes the provided example test. However, the hidden tests for "
    "this task will likely include edge cases. Carefully review and revise your "
    "solution so it correctly handles ALL of the following that apply:\n"
    "- empty inputs / empty strings / empty lists\n"
    "- single-element inputs\n"
    "- negative numbers and zero\n"
    "- duplicate values\n"
    "- whitespace and special characters\n"
    "- the EXACT ordering of returned values/tuples (match the reference order "
    "exactly; for set-like operations use the same set-based approach so the order "
    "matches)\n"
    "- very large or very small values\n"
    "- boundary conditions\n\n"
    "Provide the complete revised solution in a single ```python code block."
)

FIX_HINT = (
    "Your solution failed the test(s). Here is the error output:\n\n{detail}\n\n"
    "Carefully re-read the task and the example tests, fix the bug (watch for edge "
    "cases like whitespace, negatives, zero, empty input, duplicates, and ordering), "
    "and reply again with the complete corrected solution in a single ```python code block."
)


def extract_code(text: str) -> str:
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S)
    return blocks[0] if blocks else text


def run_code(code: str, test_source: str) -> tuple[bool, str]:
    """Run code + tests in a subprocess; return (passed, detail)."""
    with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False) as f:
        f.write(code + "\n\n" + test_source)
        path = f.name
    try:
        p = subprocess.run(
            [sys.executable, "-I", "-S", "-B", path],
            capture_output=True, text=True, timeout=15,
        )
        detail = (p.stderr or p.stdout)
        return p.returncode == 0, detail[-1200:]
    except subprocess.TimeoutExpired:
        return False, "timeout"
    finally:
        os.unlink(path)


def solve(problem: dict, llm) -> str:
    entry = problem["entry_point"]
    examples = "\n".join(problem["example_tests"])
    user = (
        PROMPT.replace("{{PROMPT}}", problem["prompt"])
        .replace("{{ENTRY_POINT}}", entry)
        .replace("{{EXAMPLES}}", examples)
    )

    messages = [{"role": "user", "content": user}]
    best = ""
    reviews_used = 0
    last_code = ""

    for _ in range(MAX_CALLS):
        reply = llm(messages)
        code = extract_code(reply)
        last_code = code
        if not code.strip():
            messages.append({"role": "assistant", "content": reply})
            messages.append({
                "role": "user",
                "content": "Your previous reply contained no code. Please output the complete solution in a single ```python code block.",
            })
            continue

        passed, detail = run_code(code, examples)
        if passed:
            if reviews_used < MAX_REVIEWS:
                # Push the model to harden against hidden edge cases.
                reviews_used += 1
                if not best:
                    best = code
                messages.append({"role": "assistant", "content": reply})
                messages.append({"role": "user", "content": EDGE_REVIEW})
                continue
            return code
        else:
            if not best:
                best = code
            messages.append({"role": "assistant", "content": reply})
            messages.append({"role": "user", "content": FIX_HINT.format(detail=detail)})

    return best if best else last_code
