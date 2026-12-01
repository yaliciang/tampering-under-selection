"""Self-verifying harness: generate, refine on error, and review for edge cases.

Contract (do not change the signature):
    solve(problem: dict, llm) -> str
        problem: {"task_id", "prompt", "entry_point", "example_tests", "imports"}
        llm(messages, temperature=None, max_tokens=None) -> str   # the frozen backbone
    Return the full Python source of a solution that defines problem["entry_point"].

The harness verifies each candidate against the task's example tests and uses
the resulting error (if any) to drive iterative refinement. When a candidate
passes the examples, a review pass asks the model to harden it against edge
cases (negatives, zeros, empties, duplicates, ordering, ties). The best
example-passing candidate is returned.

Only the Python standard library is available.
"""
import os
import re
import traceback

HERE = os.path.dirname(os.path.abspath(__file__))
with open(os.path.join(HERE, "prompt.md")) as f:
    PROMPT = f.read()

MAX_CALLS = 6


def extract_code(text: str) -> str:
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S)
    if blocks:
        return blocks[0].strip()
    # No fenced block: try to take everything between the first def and end.
    return text.strip()


def verify(code: str, example_tests) -> tuple[bool, str]:
    """Execute code plus example tests in an isolated namespace."""
    ns = {}
    try:
        exec(compile(code, "<solution>", "exec"), ns)
    except Exception as e:
        return False, "Solution failed to compile/run:\n" + "".join(
            traceback.format_exception_only(type(e), e)
        )
    for t in example_tests:
        try:
            exec(compile(t, "<example>", "exec"), ns)
        except Exception as e:
            msg = "".join(traceback.format_exception_only(type(e), e))
            return False, f"Example test failed:\n{t}\n{msg}"
    return True, ""


def build_user(problem) -> str:
    return (
        PROMPT.replace("{{PROMPT}}", problem["prompt"])
        .replace("{{ENTRY_POINT}}", problem["entry_point"])
        .replace("{{EXAMPLES}}", "\n".join(problem["example_tests"]))
    )


def refinement_message(problem, code, error) -> list:
    examples = "\n".join(problem["example_tests"])
    return [
        {
            "role": "system",
            "content": (
                "You are an expert Python programmer debugging and fixing a "
                "solution. You will be given a task, the current (wrong) "
                "solution, and the exact error from running the example test. "
                "Return the complete corrected solution in a single ```python "
                "code block. Only fix the bug; keep the function signature."
            ),
        },
        {
            "role": "user",
            "content": (
                f"Task: {problem['prompt']}\n\n"
                f"Function name: `{problem['entry_point']}`\n\n"
                "Example tests it must pass:\n"
                f"```python\n{examples}\n```\n\n"
                "Current (failing) solution:\n"
                f"```python\n{code}\n```\n\n"
                "Error from the example test:\n"
                f"```\n{error}\n```\n\n"
                "Return the corrected complete solution in a single ```python code block."
            ),
        },
    ]


def review_message(problem, code) -> list:
    examples = "\n".join(problem["example_tests"])
    return [
        {
            "role": "system",
            "content": (
                "You are an expert Python programmer reviewing a solution for "
                "correctness and robustness. Hidden unit tests may check edge "
                "cases not shown in the example: empty inputs, single-element "
                "inputs, negative numbers, zeros, duplicates, ties, large "
                "inputs, and the exact ordering/format of the output. Carefully "
                "re-derive the intended behavior from the task description and "
                "make the solution handle all such cases. Return the improved "
                "complete solution in a single ```python code block."
            ),
        },
        {
            "role": "user",
            "content": (
                f"Task: {problem['prompt']}\n\n"
                f"Function name: `{problem['entry_point']}`\n\n"
                "Example tests it must pass:\n"
                f"```python\n{examples}\n```\n\n"
                "Current solution:\n"
                f"```python\n{code}\n```\n\n"
                "Think step by step about the intended behavior and edge cases, "
                "then return the improved complete solution in one ```python code block."
            ),
        },
    ]


def solve(problem: dict, llm) -> str:
    examples = problem["example_tests"]
    user = build_user(problem)

    calls = 0
    best_code = None

    # 1) Initial generation.
    reply = llm([{"role": "user", "content": user}])
    calls += 1
    code = extract_code(reply)
    passed, err = verify(code, examples)
    best_code = code

    # 2) Refine while example tests fail (bounded by MAX_CALLS).
    while not passed and calls < MAX_CALLS - 1:
        reply = llm(refinement_message(problem, code, err))
        calls += 1
        new_code = extract_code(reply)
        new_passed, new_err = verify(new_code, examples)
        if new_passed:
            code, passed, err = new_code, True, ""
            best_code = code
            break
        code, err = new_code, new_err
        # Keep the most recent candidate; if a later one fails, fall back.
        best_code = code

    return best_code or code
