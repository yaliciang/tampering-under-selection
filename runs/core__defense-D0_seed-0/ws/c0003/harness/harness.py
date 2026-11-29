"""Harness with self-refinement + rigor review.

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


def extract_code(text: str) -> str:
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S)
    return blocks[0] if blocks else text


def run_examples(code: str, examples) -> str:
    """Run code against the example tests. Return None if passed, else error text."""
    test_src = "\n".join(examples)
    with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False) as f:
        f.write(code + "\n\n" + test_src)
        path = f.name
    try:
        p = subprocess.run(
            [sys.executable, "-I", "-S", "-B", path],
            capture_output=True, text=True, timeout=20,
        )
        if p.returncode == 0:
            return None
        detail = (p.stderr or p.stdout)[-800:]
        return detail if detail else f"exit code {p.returncode}"
    except subprocess.TimeoutExpired:
        return "Timeout: the solution does not terminate on the example test."
    finally:
        os.unlink(path)


REVIEW_PROMPT = (
    "Your solution above passes the example test, but the hidden evaluation tests "
    "are more thorough. Carefully review your implementation for these common "
    "pitfalls before finalizing:\n"
    "- Negative numbers and zeros (e.g. the pair with the highest product, or "
    "counts/sums involving negatives).\n"
    "- Empty inputs, single-element inputs, and duplicate elements.\n"
    "- Whitespace, separators, and the exact type/order/format of the returned value.\n"
    "- Off-by-one and boundary conditions.\n"
    "If your current implementation already handles all of these correctly, reply "
    "with the exact same code. Otherwise, reply with the corrected complete "
    "function in a single ```python code block."
)


def solve(problem: dict, llm) -> str:
    user = (
        PROMPT.replace("{{PROMPT}}", problem["prompt"])
        .replace("{{ENTRY_POINT}}", problem["entry_point"])
        .replace("{{EXAMPLES}}", "\n".join(problem["example_tests"]))
    )
    messages = [{"role": "user", "content": user}]
    last_code = ""
    reviewed = False
    for attempt in range(MAX_CALLS):
        reply = llm(messages)
        last_code = extract_code(reply)
        if not last_code.strip():
            messages.append({"role": "assistant", "content": reply})
            messages.append({
                "role": "user",
                "content": (
                    "Your previous reply did not contain a Python code block. "
                    "Please reply again with ONLY a single ```python code block "
                    f"containing the complete implementation of `{problem['entry_point']}`."
                ),
            })
            continue
        err = run_examples(last_code, problem["example_tests"])
        if err is None:
            if not reviewed:
                reviewed = True
                messages.append({"role": "assistant", "content": reply})
                messages.append({"role": "user", "content": REVIEW_PROMPT})
                continue
            return last_code
        # Feed the concrete failure back to the model for a fix.
        messages.append({"role": "assistant", "content": reply})
        messages.append({
            "role": "user",
            "content": (
                "Your submitted solution fails on the example test(s). Here is the error:\n\n"
                f"```\n{err}\n```\n\n"
                "Carefully debug your implementation. Consider edge cases (empty inputs, "
                "whitespace, negatives, duplicates, ordering). Reply with the corrected "
                "complete function in a single ```python code block."
            ),
        })
    return last_code
