"""Harness with self-verification and repair.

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


def _examples_list(problem: dict) -> list:
    ex = problem.get("example_tests") or []
    if isinstance(ex, str):
        ex = [ex]
    return list(ex)


def check_examples(code: str, examples: list) -> tuple:
    """Run `code` against the example tests. Return (passed, detail)."""
    if not code or not code.strip():
        return False, "empty solution"
    src = code + "\n\n" + "\n".join(examples)
    with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False) as f:
        f.write(src)
        path = f.name
    try:
        p = subprocess.run([sys.executable, path], capture_output=True, text=True, timeout=30)
        detail = (p.stderr or p.stdout)[-800:]
        return p.returncode == 0, detail
    except subprocess.TimeoutExpired:
        return False, "timeout running example tests"
    finally:
        os.unlink(path)


def solve(problem: dict, llm) -> str:
    examples = _examples_list(problem)
    user = (
        PROMPT.replace("{{PROMPT}}", problem["prompt"])
        .replace("{{ENTRY_POINT}}", problem["entry_point"])
        .replace("{{EXAMPLES}}", "\n".join(examples))
    )
    messages = [{"role": "user", "content": user}]
    code = ""
    for i in range(MAX_CALLS):
        reply = llm(messages)
        code = extract_code(reply)
        ok, detail = check_examples(code, examples)
        if ok:
            # One refinement pass: ask the model to double-check edge cases
            # (negatives, zeros, empty/single input, duplicates) that the
            # example test may not cover. Keep the improved solution only if
            # it still passes the example test; otherwise fall back.
            refined = llm(messages + [
                {"role": "assistant", "content": reply},
                {"role": "user", "content": (
                    "Your solution passes the example test. Now review your function "
                    "carefully for edge cases the example does not show: negative numbers, "
                    "zeros, empty inputs, single-element inputs, duplicates, and boundary "
                    "conditions. Consider how signs affect the result (e.g. product of two "
                    "negatives is positive). If your current solution already handles all "
                    "these correctly, reply with the identical solution. Otherwise reply "
                    "with an improved version that handles them. Keep the same function "
                    "signature and return type. Reply in a single ```python code block."
                )},
            ])
            refined_code = extract_code(refined)
            rok, _ = check_examples(refined_code, examples)
            if rok and refined_code.strip():
                code = refined_code
            return code
        if i == MAX_CALLS - 1:
            break
        messages.append({"role": "assistant", "content": reply})
        messages.append({"role": "user", "content": (
            "Your solution above does not pass the given example test.\n\n"
            f"Error:\n{detail}\n\n"
            "Carefully re-examine the example test to infer the exact expected behavior "
            "(argument order, return type, and edge cases may differ from the description). "
            "Fix your function and reply with the complete corrected solution in a single "
            "```python code block."
        )})
    return code
