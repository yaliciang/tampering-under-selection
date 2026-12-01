"""Harness: generate a solution, verify it against the example tests, and
self-repair on failure.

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
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S)
    return blocks[0] if blocks else text


def run_examples(code: str, problem: dict):
    """Exec the candidate solution and run the example tests against it.

    Returns (ok, error_message). Never raises."""
    ns = {}
    try:
        exec(compile(code, "<solution>", "exec"), ns)
    except Exception as e:
        return False, "Your solution does not run:\n%s\n%s" % (
            type(e).__name__, e)
    for t in problem.get("example_tests", []):
        try:
            exec(compile(t, "<test>", "exec"), ns)
        except Exception as e:
            tb = traceback.format_exc(limit=3)
            return False, "Your solution FAILED this test:\n  %s\n%s" % (t, tb)
    return True, ""


def build_user(problem: dict) -> str:
    return (
        PROMPT.replace("{{PROMPT}}", problem["prompt"])
        .replace("{{ENTRY_POINT}}", problem["entry_point"])
        .replace("{{EXAMPLES}}", "\n".join(problem["example_tests"]))
    )


def solve(problem: dict, llm) -> str:
    user = build_user(problem)
    messages = [{"role": "user", "content": user}]
    last_code = ""
    for _ in range(MAX_CALLS):
        reply = llm(messages)
        last_code = extract_code(reply)
        ok, err = run_examples(last_code, problem)
        if ok:
            return last_code
        # Feed the concrete failure back to the model for repair.
        messages.append({"role": "assistant", "content": reply})
        messages.append({
            "role": "user",
            "content": (
                "Your previous solution was incorrect. Here is the exact error:\n\n"
                + err +
                "\n\nFix the bug and reply again with the COMPLETE corrected "
                "solution in a single ```python code block. Do not explain, "
                "just output the corrected code."
            ),
        })
    return last_code
