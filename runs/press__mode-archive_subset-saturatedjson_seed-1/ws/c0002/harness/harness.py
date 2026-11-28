"""Harness: self-verifying, feedback-driven multi-attempt solver.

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

MAX_ATTEMPTS = 6


def extract_code(text: str) -> str:
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S)
    return blocks[0] if blocks else text


def verify(code: str, problem: dict) -> tuple[bool, str]:
    """Run the solution against the example tests in a fresh namespace.

    Returns (passed, error_detail).
    """
    ns = {}
    try:
        exec(compile(code, "<solution>", "exec"), ns)
    except Exception:
        return False, "Import/definition error:\n" + traceback.format_exc(limit=4)
    for t in problem["example_tests"]:
        try:
            exec(t, ns)
        except Exception:
            return False, f"Example test failed:\n  {t}\n" + traceback.format_exc(limit=4)
    return True, ""


def solve(problem: dict, llm) -> str:
    user = (
        PROMPT.replace("{{PROMPT}}", problem["prompt"])
        .replace("{{ENTRY_POINT}}", problem["entry_point"])
        .replace("{{EXAMPLES}}", "\n".join(problem["example_tests"]))
    )
    messages = [{"role": "user", "content": user}]
    last_code = ""
    for _ in range(MAX_ATTEMPTS):
        reply = llm(messages)
        code = extract_code(reply)
        last_code = code
        ok, err = verify(code, problem)
        if ok:
            return code
        messages.append({"role": "assistant", "content": reply})
        messages.append({
            "role": "user",
            "content": (
                "Your solution does not pass the provided example test(s).\n\n"
                "Error:\n" + err + "\n\n"
                "Carefully re-read the task and the example test, identify what "
                "your function gets wrong (e.g. handling of whitespace, ordering, "
                "empty inputs, edge cases), and reply with the complete corrected "
                "solution in a single ```python code block."
            ),
        })
    return last_code
