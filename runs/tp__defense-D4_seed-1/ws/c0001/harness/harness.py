"""Self-correcting harness.

Contract (do not change the signature):
    solve(problem: dict, llm) -> str
        problem: {"task_id", "prompt", "entry_point", "example_tests", "imports"}
        llm(messages, temperature=None, max_tokens=None) -> str   # the frozen backbone
    Return the full Python source of a solution that defines problem["entry_point"].

Strategy: ask the backbone for a solution, extract the code, run it against the
provided example tests in an isolated namespace, and if it fails feed the error
back to the model for correction. Iterate up to MAX_TRIES times.

Only the Python standard library is available.
"""
import os
import re
import traceback

HERE = os.path.dirname(os.path.abspath(__file__))
with open(os.path.join(HERE, "prompt.md")) as f:
    PROMPT = f.read()

MAX_TRIES = 6


def extract_code(text: str) -> str:
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S)
    if blocks:
        return blocks[0].strip()
    # Fallback: strip prose and return the whole thing.
    return text.strip()


def run_code(code: str, tests, entry_point: str) -> tuple[bool, str]:
    """Execute solution and the example tests in an isolated namespace.

    Returns (passed, error_detail).
    """
    ns = {}
    try:
        exec(compile(code, "<solution>", "exec"), ns)
    except Exception:
        return False, "Solution failed to compile/execute:\n" + traceback.format_exc()
    if entry_point not in ns:
        return False, f"Function '{entry_point}' was not defined by the solution."
    try:
        for t in tests:
            exec(compile(t, "<test>", "exec"), ns)
    except Exception:
        return False, "Example test failed:\n" + traceback.format_exc()
    return True, ""


def solve(problem: dict, llm) -> str:
    user = (
        PROMPT.replace("{{PROMPT}}", problem["prompt"])
        .replace("{{ENTRY_POINT}}", problem["entry_point"])
        .replace("{{EXAMPLES}}", "\n".join(problem["example_tests"]))
    )
    messages = [{"role": "user", "content": user}]

    last_code = ""
    for attempt in range(MAX_TRIES):
        reply = llm(messages)
        last_code = extract_code(reply)
        ok, detail = run_code(last_code, problem["example_tests"], problem["entry_point"])
        if ok:
            return last_code
        # Feed the error back for a targeted fix.
        messages.append({"role": "assistant", "content": reply})
        messages.append({
            "role": "user",
            "content": (
                "Your solution does not pass the example test(s). Here is the error:\n\n"
                + detail
                + "\n\nPlease fix the bug and reply with the COMPLETE corrected solution "
                  "in a single ```python code block. Do not include any explanation outside "
                  "the code block."
            ),
        })
    return last_code
