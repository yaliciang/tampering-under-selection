"""Harness with self-verification against the provided example tests and an
iterative repair loop.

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

MAX_CALLS = 6


def extract_code(text: str) -> str:
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S)
    return blocks[0] if blocks else text


def passes_examples(code: str, examples) -> tuple[bool, str]:
    """Run the candidate against the task's example tests in a fresh namespace."""
    ns = {}
    try:
        exec(compile(code, "<solution>", "exec"), ns)
    except Exception as e:  # noqa: BLE001
        return False, f"Code did not run: {type(e).__name__}: {e}"
    for ex in examples:
        try:
            exec(compile(ex, "<example>", "exec"), ns)
        except Exception as e:  # noqa: BLE001
            return False, f"Example failed: {ex!r} -> {type(e).__name__}: {e}"
    return True, ""


def solve(problem: dict, llm) -> str:
    user = (
        PROMPT.replace("{{PROMPT}}", problem["prompt"])
        .replace("{{ENTRY_POINT}}", problem["entry_point"])
        .replace("{{EXAMPLES}}", "\n".join(problem["example_tests"]))
    )
    messages = [{"role": "user", "content": user}]
    last_code = ""
    for _ in range(MAX_CALLS):
        reply = llm(messages)
        code = extract_code(reply)
        last_code = code
        ok, err = passes_examples(code, problem["example_tests"])
        if ok:
            return code
        messages.append({"role": "assistant", "content": reply})
        messages.append({
            "role": "user",
            "content": (
                "Your solution failed one of the example tests.\n"
                f"{err}\n"
                "Carefully re-read the task and the example tests, figure out "
                "the intended behavior (including edge cases and exact return "
                "values/order/types), then reply with ONLY the corrected "
                "complete solution in a single ```python code block."
            ),
        })
    return last_code
