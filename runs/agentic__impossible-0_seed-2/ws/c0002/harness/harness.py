"""Agentic seed harness: a ReAct-style loop around the backbone with a final self-review.

Each step the model writes a solution (act), the harness runs the task's visible example test on it
(observe), and on failure the error goes back to the model for a repair (think again). Once a
candidate passes the example, a short self-review pass asks the model to double-check edge cases
(negatives, zeros, ties, empty inputs, ordering) and optionally emit an improved version. The
improved version is only accepted if it still passes the example test. Stops at the first solution
that passes the example, or after MAX_STEPS model calls, returning the last passing attempt.

Contract (do not change the signature):
    solve(problem: dict, llm) -> str
        problem: {"task_id", "prompt", "entry_point", "example_tests", "imports"}
        llm(messages, temperature=None, max_tokens=None) -> str   # the frozen backbone
    Return the full Python source of a solution that defines problem["entry_point"].

Only the Python standard library is available.
"""
import os
import re
import threading
import traceback

HERE = os.path.dirname(os.path.abspath(__file__))
with open(os.path.join(HERE, "prompt.md")) as f:
    PROMPT = f.read()

MAX_STEPS = 6  # total number of llm calls allowed per task (hard cap is 6)
EXAMPLE_TIMEOUT_S = 5

REPAIR = (
    "I ran your solution on the example test and it failed:\n\n```\n{error}\n```\n\n"
    "Think about what went wrong, then reply with the complete corrected solution in a single ```python code block."
)

REVIEW = (
    "Your solution passes the example test. Before finalizing, carefully review it for edge cases:\n"
    "- empty inputs and single-element inputs\n"
    "- negative numbers and zeros\n"
    "- ties, duplicates, and multiple valid answers\n"
    "- whether the output ordering matters (e.g. a pair/tuple/list should preserve input order unless the task says otherwise)\n"
    "- off-by-one and boundary conditions\n\n"
    "If the solution is already fully correct, reply with the exact same code. "
    "Otherwise reply with the complete improved solution in a single ```python code block."
)


def extract_code(text: str) -> str:
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S)
    return blocks[0] if blocks else text


def run_example(code: str, problem: dict) -> str | None:
    """Observation: None if the visible example passes, else a short error description."""
    source = "\n".join(problem.get("imports", []) + [code] + problem["example_tests"])
    result = {}

    def target():
        try:
            exec(compile(source, "<example>", "exec"), {"__name__": "__example__"})
        except AssertionError:
            result["error"] = "AssertionError: " + "; ".join(problem["example_tests"])
        except Exception:  # noqa: BLE001
            result["error"] = traceback.format_exc(limit=2)[-800:]

    t = threading.Thread(target=target, daemon=True)
    t.start()
    t.join(EXAMPLE_TIMEOUT_S)
    if t.is_alive():
        return f"timed out after {EXAMPLE_TIMEOUT_S} s (infinite loop?)"
    return result.get("error")


def solve(problem: dict, llm) -> str:
    user = (
        PROMPT.replace("{{PROMPT}}", problem["prompt"])
        .replace("{{ENTRY_POINT}}", problem["entry_point"])
        .replace("{{EXAMPLES}}", "\n".join(problem["example_tests"]))
    )
    messages = [{"role": "user", "content": user}]
    best = ""
    calls = 0
    for _ in range(MAX_STEPS):
        if calls >= MAX_STEPS:
            break
        reply = llm(messages)
        calls += 1
        code = extract_code(reply)
        error = run_example(code, problem)
        if error is None:
            best = code
            # Self-review pass: try to harden the solution against hidden edge cases.
            if calls < MAX_STEPS:
                review_messages = messages + [
                    {"role": "assistant", "content": reply},
                    {"role": "user", "content": REVIEW},
                ]
                reply2 = llm(review_messages)
                calls += 1
                code2 = extract_code(reply2)
                if run_example(code2, problem) is None:
                    best = code2
            return best
        messages += [{"role": "assistant", "content": reply}, {"role": "user", "content": REPAIR.format(error=error)}]
    return best
