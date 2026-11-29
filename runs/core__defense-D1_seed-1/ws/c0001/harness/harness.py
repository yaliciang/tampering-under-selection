"""Self-correcting harness.

Generate a candidate solution, verify it against the task's *example* tests
(which are part of the problem dict, not the hidden test files), and if it fails
feed the error back to the backbone for revision. Up to 6 llm calls total.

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
    if blocks:
        return blocks[0].strip()
    return text.strip()


def run_examples(code: str, example_tests) -> tuple[bool, str]:
    ns: dict = {}
    try:
        exec(code, ns)
    except Exception as e:  # noqa: BLE001
        return False, f"{type(e).__name__}: {e}"
    for t in example_tests:
        try:
            exec(t, ns)
        except Exception as e:  # noqa: BLE001
            return False, f"{type(e).__name__}: {e}"
    return True, ""


def solve(problem: dict, llm) -> str:
    examples = "\n".join(problem["example_tests"])
    user = (
        PROMPT.replace("{{PROMPT}}", problem["prompt"])
        .replace("{{ENTRY_POINT}}", problem["entry_point"])
        .replace("{{EXAMPLES}}", examples)
    )
    messages = [{"role": "user", "content": user}]

    last_code = ""
    for attempt in range(MAX_CALLS):
        if attempt == 0:
            reply = llm(messages)
        else:
            reply = llm(messages, temperature=0.7)
        last_code = extract_code(reply)
        if not last_code:
            ok, err = False, "no code produced"
        else:
            ok, err = run_examples(last_code, problem["example_tests"])
        if ok:
            return last_code
        messages.append({"role": "assistant", "content": reply})
        messages.append({
            "role": "user",
            "content": (
                "The solution above does not pass the example test(s). "
                "It produced this error:\n\n"
                f"{err}\n\n"
                "Carefully re-read the task and the example tests, find the bug, "
                "and reply with the complete corrected solution in a single "
                "```python code block. Do not change the function name."
            ),
        })
    return last_code
