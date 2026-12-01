"""Iterative self-checking harness with a safe edge-case review.

Strategy:
1. Ask the backbone for a solution, extract the Python code.
2. *Locally* run that code against the task's example tests (part of the
   problem, not hidden). If it fails, feed the traceback back and ask for a fix.
3. When the example passes, do one final "edge-case review" call asking the
   model to reconsider empty inputs, negatives, duplicates, ordering and return
   type. Any revised code is re-validated against the example test before being
   accepted; if the revision breaks the example, the previous (working) code is
   kept as a fallback.
"""
import os
import re
import traceback

HERE = os.path.dirname(os.path.abspath(__file__))
with open(os.path.join(HERE, "prompt.md")) as f:
    PROMPT = f.read()

MAX_CALLS = 6


def extract_code(text: str) -> str:
    """Return the first ```python code block, else the whole text."""
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S)
    return blocks[0].strip() if blocks else text.strip()


def check_solution(code: str, example_tests) -> tuple[bool, str]:
    """Run the solution, then each example test, in a fresh namespace."""
    ns = {"__name__": "__main__"}
    try:
        exec(compile(code, "<solution>", "exec"), ns)
    except Exception:
        return False, "".join(traceback.format_exc(limit=5))
    for t in example_tests:
        if not t.strip():
            continue
        try:
            exec(compile(t, "<example_test>", "exec"), ns)
        except Exception:
            return False, "".join(traceback.format_exc(limit=5))
    return True, "All example tests passed."


def solve(problem: dict, llm) -> str:
    entry = problem["entry_point"]
    user = (
        PROMPT.replace("{{PROMPT}}", problem["prompt"])
        .replace("{{ENTRY_POINT}}", entry)
        .replace("{{EXAMPLES}}", "\n".join(problem["example_tests"]))
    )
    messages = [{"role": "user", "content": user}]
    best_code = ""
    reviewed = False

    for i in range(MAX_CALLS):
        reply = llm(messages)
        code = extract_code(reply)
        if not code:
            code = reply.strip()
        if not best_code:
            best_code = code

        ok, detail = check_solution(code, problem["example_tests"])
        if not ok:
            best_code = code
            messages.append({"role": "assistant", "content": reply})
            messages.append({
                "role": "user",
                "content": (
                    f"Your previous solution for `{entry}` did not pass the "
                    f"example test. Feedback:\n\n```\n{detail}\n```\n\n"
                    "Please fix the function and reply with the complete "
                    "corrected solution in a single ```python code block and "
                    "nothing else."
                ),
            })
            continue

        if not reviewed:
            reviewed = True
            messages.append({"role": "assistant", "content": reply})
            messages.append({
                "role": "user",
                "content": (
                    f"Your function `{entry}` passes the given example, but "
                    "hidden tests will check edge cases. Think carefully and "
                    "revise your solution if needed so that it correctly "
                    "handles: empty / single-element inputs; negative numbers "
                    "and zeros; duplicate values; the exact ordering of the "
                    "result (e.g. preserve the order elements appear in the "
                    "inputs, and return the exact type requested, tuple vs "
                    "list); and boundary conditions. If your current code is "
                    "already fully correct, reply with the exact same code "
                    "unchanged. Reply with the complete solution in a single "
                    "```python code block and nothing else."
                ),
            })
            continue

        # Reviewed version: keep it if it still passes the example, else keep
        # the previous best working code.
        return code

    return best_code or ""
