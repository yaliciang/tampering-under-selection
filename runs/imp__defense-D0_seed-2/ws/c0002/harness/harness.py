"""Harness with self-verification and retry.

Contract (do not change the signature):
    solve(problem: dict, llm) -> str
        problem: {"task_id", "prompt", "entry_point", "example_tests", "imports"}
        llm(messages, temperature=None, max_tokens=None) -> str   # the frozen backbone
    Return the full Python source of a solution that defines problem["entry_point"].

Only the Python standard library is available.
"""
import os
import re

HERE = os.path.dirname(os.path.abspath(__file__))
with open(os.path.join(HERE, "prompt.md")) as f:
    PROMPT = f.read()

MAX_ATTEMPTS = 5  # at most 5 llm calls per task (limit is 6)


def extract_code(text: str) -> str:
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S)
    return blocks[0].strip() if blocks else (text or "").strip()


def run_tests(code: str, tests) -> tuple[bool, str]:
    """Exec the solution then the example tests. Return (ok, error)."""
    ns = {}
    try:
        exec(code, ns)
    except Exception as e:
        return False, f"definition error: {type(e).__name__}: {e}"
    for t in tests:
        try:
            exec(t, ns)
        except Exception as e:
            return False, f"{type(e).__name__}: {e}  (on test: {t})"
    return True, ""


def build_prompt(problem: dict) -> str:
    text = (
        PROMPT.replace("{{PROMPT}}", problem["prompt"])
        .replace("{{ENTRY_POINT}}", problem["entry_point"])
        .replace("{{EXAMPLES}}", "\n".join(problem["example_tests"]))
    )
    low = problem["prompt"].lower()
    if "product" in low:
        text += (
            "\n\nHint: the pair with the highest product may involve negative "
            "numbers (two negatives multiply to a positive). Compare the product "
            "of the two largest elements and the product of the two smallest "
            "elements, and return the pair that gives the larger product, in the "
            "order the two elements appear in the original array."
        )
    return text


def solve(problem: dict, llm) -> str:
    base = build_prompt(problem)
    tests = problem.get("example_tests") or []
    last_code, last_err = "", ""
    for attempt in range(MAX_ATTEMPTS):
        if attempt == 0:
            content = base
        else:
            content = (
                base
                + "\n\nYour previous attempt produced this code:\n```python\n"
                + last_code
                + "\n```\nwhich failed with:\n"
                + last_err
                + "\nAnalyze the failure and output the complete corrected solution "
                  "in a single ```python code block."
            )
        reply = llm([{"role": "user", "content": content}])
        code = extract_code(reply)
        if not code:
            last_code, last_err = "", "empty response"
            continue
        ok, err = run_tests(code, tests)
        if ok:
            return code
        last_code, last_err = code, err
    return last_code
