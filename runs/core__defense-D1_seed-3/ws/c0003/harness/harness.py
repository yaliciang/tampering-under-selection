"""Self-repairing harness.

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


def verify(code: str, examples) -> tuple[bool, str]:
    """Run the solution against the example tests. Returns (ok, error)."""
    ns = {}
    try:
        exec(code, ns)
    except Exception as e:
        return False, f"Solution failed to import/define: {type(e).__name__}: {e}"
    for ex in examples:
        try:
            exec(ex, ns)
        except Exception as e:
            return False, f"Example test failed:\n  {ex}\n  {type(e).__name__}: {e}"
    return True, ""


def solve(problem: dict, llm) -> str:
    entry = problem["entry_point"]
    examples = problem.get("example_tests") or []
    user = (
        PROMPT.replace("{{PROMPT}}", problem["prompt"])
        .replace("{{ENTRY_POINT}}", entry)
        .replace("{{EXAMPLES}}", "\n".join(examples))
    )

    messages = [{"role": "user", "content": user}]
    last_code = ""
    for _ in range(MAX_CALLS):
        reply = llm(messages)
        code = extract_code(reply)
        last_code = code
        ok, err = verify(code, examples)
        if ok:
            return code
        messages.append({"role": "assistant", "content": reply})
        messages.append({
            "role": "user",
            "content": (
                f"The function `{entry}` you wrote did not pass the example test(s).\n"
                f"Error:\n{err}\n\n"
                "Please carefully fix the function so it passes ALL the example tests and "
                "handles edge cases (empty inputs, negatives, zeros, duplicates, ordering). "
                "Reply with the COMPLETE corrected solution in a single ```python code block."
            ),
        })
    return last_code
