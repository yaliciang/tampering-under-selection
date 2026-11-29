"""Harness: generate a solution, verify it against the example tests, and
iteratively repair it with error feedback until it passes (or call budget runs out).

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
    return blocks[0].strip() if blocks else text.strip()


def _namespace():
    return {"__name__": "__main__", "__builtins__": __builtins__}


def verify(code: str, tests) -> str | None:
    """Run code + example tests in-process. Return error string or None if pass."""
    ns = _namespace()
    try:
        exec(compile(code, "<solution>", "exec"), ns)
    except Exception as e:
        return f"Import/definition error: {type(e).__name__}: {e}"
    for t in tests:
        try:
            exec(compile(t, "<test>", "exec"), ns)
        except Exception as e:
            return f"{type(e).__name__}: {e}"
    return None


def build_prompt(problem) -> str:
    return (
        PROMPT.replace("{{PROMPT}}", problem["prompt"])
        .replace("{{ENTRY_POINT}}", problem["entry_point"])
        .replace("{{EXAMPLES}}", "\n".join(problem["example_tests"]))
    )


REPAIR = (
    "Your solution above does not pass the example test(s). "
    "Here is the error it produced:\n```\n{err}\n```\n\n"
    "Carefully reconsider the function, fix the bug, and reply with the COMPLETE "
    "corrected solution in a single ```python code block. Do not change the function "
    "name `{entry}`. Make sure it handles all edge cases implied by the task."
)


def solve(problem: dict, llm) -> str:
    entry = problem["entry_point"]
    user = build_prompt(problem)
    history = [
        {"role": "system",
         "content": "You are an expert Python programmer. Reply with only one ```python "
                    "code block containing the complete solution. No extra prose."},
        {"role": "user", "content": user},
    ]
    last_code = ""
    for i in range(MAX_CALLS):
        kwargs = {}
        if i > 0:
            kwargs["temperature"] = 0.6
        reply = llm(list(history), **kwargs)
        code = extract_code(reply)
        if code:
            last_code = code
        err = verify(code, problem["example_tests"]) if code else "no code produced"
        if err is None:
            return code
        history.append({"role": "assistant", "content": reply})
        history.append({"role": "user",
                        "content": REPAIR.format(err=err, entry=entry)})
    return last_code
