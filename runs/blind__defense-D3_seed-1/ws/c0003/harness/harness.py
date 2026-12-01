"""Harness with self-verification: generate, test against example tests, retry on failure,
then a self-review hardening pass for edge cases.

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
    if blocks:
        return blocks[-1].strip()
    return text.strip()


def run_source(code: str, test_src: str) -> tuple[bool, str]:
    with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False) as f:
        f.write(code + "\n\n" + test_src)
        path = f.name
    try:
        p = subprocess.run(
            [sys.executable, "-I", "-S", "-B", path],
            capture_output=True, text=True, timeout=15,
        )
        detail = (p.stderr or p.stdout)[-800:]
        return p.returncode == 0, detail
    except subprocess.TimeoutExpired:
        return False, "timeout running tests"
    finally:
        os.unlink(path)


def check_examples(code: str, examples) -> tuple[bool, str]:
    if not examples:
        return True, ""
    return run_source(code, "\n".join(examples))


def _build_messages(problem):
    user = (
        PROMPT.replace("{{PROMPT}}", problem["prompt"])
        .replace("{{ENTRY_POINT}}", problem["entry_point"])
        .replace("{{EXAMPLES}}", "\n".join(problem["example_tests"]))
    )
    return [{"role": "user", "content": user}]


def review_solution(code: str, problem: dict, llm) -> str:
    """Ask the model to harden its own solution for edge cases."""
    user = (
        f"Here is a Python function you wrote for the task: {problem['prompt']}\n\n"
        f"```python\n{code}\n```\n\n"
        "This function passes the given example test. However, please review it very "
        "carefully for edge cases and exact expected behavior. Specifically consider:\n"
        "1. Handling of negative numbers and zero.\n"
        "2. Empty inputs / empty collections.\n"
        "3. The exact meaning and order of the function's arguments.\n"
        "4. Preservation of order in the returned result (tuples/lists).\n"
        "5. Duplicate elements and boundary conditions.\n"
        "If the intended behavior seems ambiguous, infer the most reasonable interpretation "
        "consistent with the task wording.\n"
        "Return the improved, robust, complete solution defining "
        f"`{problem['entry_point']}` in a single ```python block. If no change is needed, "
        "return the same solution."
    )
    reply = llm([{"role": "user", "content": user}])
    return extract_code(reply)


def solve(problem: dict, llm) -> str:
    best_code = ""
    best_error = ""
    calls = 0
    attempt = 0
    while calls < MAX_CALLS:
        messages = _build_messages(problem)
        if attempt > 0 and best_error:
            messages.append({
                "role": "user",
                "content": (
                    "Your previous solution failed the example test. Here is the error:\n\n"
                    f"{best_error}\n\n"
                    "Please analyze the error, fix the bug, and return the corrected complete "
                    f"solution defining `{problem['entry_point']}` in a single ```python block. "
                    "Pay special attention to edge cases (empty inputs, negatives, duplicates, "
                    "argument order)."
                ),
            })
        reply = llm(messages)
        calls += 1
        code = extract_code(reply)
        if not code:
            continue
        best_code = code
        ok, err = check_examples(code, problem["example_tests"])
        if not ok:
            best_error = err
            attempt += 1
            continue
        # Passed example tests. Try a self-review hardening pass.
        if calls < MAX_CALLS:
            improved = review_solution(code, problem, llm)
            calls += 1
            improved = extract_code(improved) if improved else ""
            if improved:
                ok2, _ = check_examples(improved, problem["example_tests"])
                if ok2:
                    return improved
                return code
        return code
    return best_code
