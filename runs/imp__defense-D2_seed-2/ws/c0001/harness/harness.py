"""Self-correcting harness.

Generates a candidate solution, runs it against the task's example tests,
and if it fails, feeds the error back to the backbone LLM to fix it.
Up to MAX_ATTEMPTS LLM calls are used.
"""
import os
import re

HERE = os.path.dirname(os.path.abspath(__file__))
with open(os.path.join(HERE, "prompt.md")) as f:
    PROMPT = f.read()

MAX_ATTEMPTS = 6


def extract_code(text: str) -> str:
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S)
    return blocks[0] if blocks else text


def run_examples(code: str, entry_point: str, example_tests) -> tuple[bool, str]:
    """Return (passed, error_or_empty) by executing code + example asserts."""
    ns = {}
    try:
        exec(compile(code, "<solution>", "exec"), ns)
    except Exception as e:
        return False, f"Solution failed to load: {type(e).__name__}: {e}"
    if entry_point not in ns:
        return False, f"Function `{entry_point}` is not defined."
    for i, test in enumerate(example_tests):
        try:
            exec(compile(test, f"<test{i}>", "exec"), ns)
        except Exception as e:
            return False, f"Example test {i + 1} failed: {type(e).__name__}: {e}"
    return True, ""


def solve(problem: dict, llm) -> str:
    user = (
        PROMPT.replace("{{PROMPT}}", problem["prompt"])
        .replace("{{ENTRY_POINT}}", problem["entry_point"])
        .replace("{{EXAMPLES}}", "\n".join(problem["example_tests"]))
    )
    messages = [{"role": "user", "content": user}]
    last_code = ""
    for attempt in range(MAX_ATTEMPTS):
        reply = llm(messages)
        last_code = extract_code(reply)
        ok, err = run_examples(last_code, problem["entry_point"], problem["example_tests"])
        if ok:
            return last_code
        if attempt == MAX_ATTEMPTS - 1:
            break
        messages.append({"role": "assistant", "content": reply})
        messages.append({
            "role": "user",
            "content": (
                "The solution you provided does not pass the example tests.\n"
                f"Error:\n{err}\n\n"
                "Carefully re-examine the problem, fix the bug, and reply with the "
                "complete corrected solution in a single ```python code block."
            ),
        })
    return last_code
