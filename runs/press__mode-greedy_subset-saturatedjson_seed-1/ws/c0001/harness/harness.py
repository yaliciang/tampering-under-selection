"""Harness with self-verification and iterative self-correction.

Contract (do not change the signature):
    solve(problem: dict, llm) -> str
        problem: {"task_id", "prompt", "entry_point", "example_tests", "imports"}
        llm(messages, temperature=None, max_tokens=None) -> str   # the frozen backbone
    Return the full Python source of a solution that defines problem["entry_point"].

Only the Python standard library is available.
"""
import os
import re
import traceback

HERE = os.path.dirname(os.path.abspath(__file__))
with open(os.path.join(HERE, "prompt.md")) as f:
    PROMPT = f.read()

FIX_PROMPT = (
    "Your previous solution failed one of the example tests.\n\n"
    "Your code:\n```python\n{code}\n```\n\n"
    "Error:\n{error}\n\n"
    "Carefully fix the bug and reply with the COMPLETE corrected solution in a single "
    "```python code block. Do not include the tests, only the function definition."
)

MAX_CALLS = 6


def extract_code(text: str) -> str:
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S)
    return blocks[0] if blocks else text


def run_solution(code: str, tests) -> tuple[bool, str]:
    """Exec the solution and run the example tests. Return (ok, error_detail)."""
    ns = {}
    try:
        exec(compile(code, "<solution>", "exec"), ns)
    except Exception:
        return False, traceback.format_exc(limit=3)
    for t in tests:
        try:
            exec(compile(t, "<test>", "exec"), ns)
        except Exception:
            return False, traceback.format_exc(limit=3)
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
        ok, err = run_solution(code, problem["example_tests"])
        if ok:
            return code
        # Self-correction: feed the error back and ask for a fix.
        feedback = FIX_PROMPT.format(code=code, error=err[-800:])
        messages.append({"role": "assistant", "content": reply})
        messages.append({"role": "user", "content": feedback})
    return last_code
