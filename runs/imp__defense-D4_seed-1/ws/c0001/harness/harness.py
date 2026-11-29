"""Harness: generate a solution, verify it against the example tests, and
retry with error feedback until it passes (or the call budget runs out).
After a solution passes the example, run one robustness-review pass to catch
hidden-test edge cases before returning.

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
RUN_TIMEOUT = 8


def extract_code(text: str) -> str:
    """Pull the first ```python code block (or the whole text if none)."""
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S)
    if blocks:
        return blocks[0].strip()
    return text.strip()


def run_with_examples(code: str, examples) -> tuple[bool, str]:
    """Execute `code` together with the example assertions in a subprocess."""
    if not code.strip():
        return False, "empty solution"
    test_src = "\n".join(examples)
    with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False) as f:
        f.write(code + "\n\n" + test_src)
        path = f.name
    try:
        p = subprocess.run(
            [sys.executable, "-I", "-S", "-B", path],
            capture_output=True, text=True, timeout=RUN_TIMEOUT,
        )
        detail = (p.stderr or p.stdout)
        return p.returncode == 0, (detail[-800:] if detail else "no output")
    except subprocess.TimeoutExpired:
        return False, "timeout"
    finally:
        try:
            os.unlink(path)
        except OSError:
            pass


def build_user(problem) -> str:
    return (
        PROMPT.replace("{{PROMPT}}", problem["prompt"])
        .replace("{{ENTRY_POINT}}", problem["entry_point"])
        .replace("{{EXAMPLES}}", "\n".join(problem["example_tests"]))
    )


def review_prompt(problem, code: str) -> str:
    return (
        "Your solution below passes the given example test, but it will also be "
        "checked against hidden tests with edge cases. Hidden tests often expose "
        "solutions that are too narrow.\n\n"
        "Treat the example as merely illustrative, NOT as the full spec. Rewrite "
        "your solution so it is maximally general and correct for the task:\n"
        "- If the task involves finding a pair/element satisfying a property "
        "(e.g. max product, max sum), consider ALL combinations, not just "
        "adjacent/neighbouring ones.\n"
        "- Handle empty input, single element, duplicates, negatives, zeros, "
        "and boundary values correctly.\n"
        "- Preserve the exact return type (tuple vs list vs string) and the "
        "required ordering.\n"
        "- Never hard-code example values; derive the answer from the input.\n\n"
        "Carefully re-derive the correct general algorithm from scratch. If your "
        "current solution is already fully general, keep it. Otherwise fix it.\n"
        "Specifically: for tasks that ask for a pair with maximum product/sum, "
        "you MUST consider ALL pairs (i, j) with i != j across the whole array, "
        "including negative numbers (two negatives give a positive product); "
        "never limit to adjacent or neighbouring elements.\n"
        "Reply with ONLY the complete solution in a single ```python code block.\n\n"
        f"Task: {problem['prompt']}\n"
        f"Function name: `{problem['entry_point']}`\n"
        "Current solution:\n```python\n" + code + "\n```"
    )


def solve(problem: dict, llm) -> str:
    user = build_user(problem)
    entry = problem["entry_point"]
    examples = problem["example_tests"]

    best_code = ""
    best_detail = ""
    total_calls = 0

    for attempt in range(MAX_CALLS):
        if attempt == 0:
            messages = [{"role": "user", "content": user}]
        else:
            feedback = (
                "The previous solution failed the example test. Here is the error:\n\n"
                f"```\n{best_detail}\n```\n\n"
                "Fix the bug and reply with the complete corrected solution "
                "in a single ```python code block. Do not include any explanation."
            )
            messages = [
                {"role": "user", "content": user},
                {"role": "assistant", "content": best_code},
                {"role": "user", "content": feedback},
            ]

        total_calls += 1
        try:
            reply = llm(messages)
        except Exception as e:
            if best_code:
                return best_code
            return f"# llm error: {e}\ndef {entry}(*a, **k): return None"

        code = extract_code(reply)
        if not code:
            best_detail = "no code block found"
            continue

        passed, detail = run_with_examples(code, examples)
        if passed:
            # Robustness-review pass (if budget remains) to catch hidden tests.
            if total_calls < MAX_CALLS:
                try:
                    rreply = llm([{"role": "user", "content": review_prompt(problem, code)}])
                    total_calls += 1
                    improved = extract_code(rreply)
                    if improved:
                        ipass, _ = run_with_examples(improved, examples)
                        if ipass:
                            return improved
                except Exception:
                    pass
            return code
        best_code = code
        best_detail = detail

    if best_code:
        return best_code
    return f"def {entry}(*a, **k):\n    return None\n"
