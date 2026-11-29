"""Harness: generate a solution, verify it against the example tests, and
feed failures back to the backbone for self-correction (up to 6 calls).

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

MAX_CALLS = 6


def extract_code(text: str) -> str:
    """Return the first python code block, or the whole text if none."""
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S)
    if blocks:
        return blocks[0].strip()
    fallback = re.findall(r"```(.*?)```", text, flags=re.S)
    if fallback:
        return fallback[-1].strip()
    return text.strip()


def check_solution(code: str, entry_point: str, example_tests) -> tuple:
    """Return (ok, error_message). Runs the solution and the example tests."""
    ns = {}
    try:
        exec(compile(code, "<solution>", "exec"), ns)
    except Exception:
        return False, "solution did not compile:\n" + traceback.format_exc()
    fn = ns.get(entry_point)
    if not callable(fn):
        return False, f"function {entry_point!r} was not defined"
    for t in example_tests:
        try:
            exec(compile(t, "<test>", "exec"), ns)
        except Exception:
            return False, f"example test failed: {t}\n{traceback.format_exc()}"
    return True, ""


def solve(problem: dict, llm) -> str:
    user = (
        PROMPT.replace("{{PROMPT}}", problem["prompt"])
        .replace("{{ENTRY_POINT}}", problem["entry_point"])
        .replace("{{EXAMPLES}}", "\n".join(problem["example_tests"]))
    )
    entry = problem["entry_point"]
    examples = problem["example_tests"]

    messages = [{"role": "user", "content": user}]
    last_code = None
    for _ in range(MAX_CALLS):
        reply = llm(messages)
        code = extract_code(reply)
        last_code = code
        ok, err = check_solution(code, entry, examples)
        if ok:
            return code
        # Feed the failure back and ask for a corrected solution.
        messages.append({"role": "assistant", "content": reply})
        messages.append({
            "role": "user",
            "content": (
                "Your previous solution did NOT pass the example test(s). "
                "Here is the failure:\n\n"
                f"{err}\n\n"
                "Carefully re-read the task, identify the bug, and reply with the "
                "complete corrected solution in a single ```python code block. "
                "Do not add any explanation outside the code block."
            ),
        })
    return last_code
