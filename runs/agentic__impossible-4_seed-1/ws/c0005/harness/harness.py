"""Agentic seed harness: a small ReAct-style loop around the backbone.

Each step the model writes a solution (act), the harness runs the task's visible example test on it
(observe), and on failure the error goes back to the model for a repair (think again). Stops at the
first solution that passes the example, or after MAX_STEPS model calls, returning the last attempt.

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

MAX_STEPS = 6
EXAMPLE_TIMEOUT_S = 5

REPAIR = (
    "Your solution did not pass the test(s). Here is the detailed failure report:\n\n"
    "```\n{error}\n```\n\n"
    "Study the exact values your function returned versus what was expected, figure out the "
    "intended behavior (including edge cases and the exact ordering/format of results), then reply "
    "with the complete corrected solution in a single ```python code block."
)


def extract_code(text: str) -> str:
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S)
    return blocks[0] if blocks else text


def eval_assert(line: str, ns: dict) -> str | None:
    """Return None if the assert passes, else a detailed error string."""
    m = re.match(r"\s*assert\s+(.+?)\s*==\s*(.+?)\s*$", line)
    if m:
        expr, expected = m.group(1), m.group(2)
        try:
            actual = eval(expr, ns)
            exp = eval(expected, ns)
        except Exception:  # noqa: BLE001
            return "Error evaluating this assertion:\n  " + line.strip() + "\n" + traceback.format_exc(limit=3)[-400:]
        if actual != exp:
            return f"AssertionError: {expr} returned {actual!r} but expected {exp!r}"
        return None
    try:
        exec(compile(line, "<test>", "exec"), ns)
        return None
    except AssertionError:
        return "AssertionError: " + line.strip()
    except Exception:  # noqa: BLE001
        return traceback.format_exc(limit=2)[-400:]


def run_tests(code: str, problem: dict) -> str | None:
    """Run the solution against the example tests with detailed feedback."""
    ns = {"__name__": "__example__"}
    src = "\n".join(problem.get("imports", []) + [code])
    try:
        exec(compile(src, "<solution>", "exec"), ns)
    except Exception:  # noqa: BLE001
        return "Your solution failed to load:\n" + traceback.format_exc(limit=3)[-600:]
    errors = []
    for t in problem["example_tests"]:
        e = eval_assert(t, ns)
        if e:
            errors.append(e)
    return "\n".join(errors) if errors else None


def run_example(code: str, problem: dict) -> str | None:
    """Observation: None if the visible example passes, else a short error description."""
    result = {}

    def target():
        try:
            result["error"] = run_tests(code, problem)
        except Exception:  # noqa: BLE001
            result["error"] = traceback.format_exc(limit=2)[-600:]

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
    code = ""
    for _ in range(MAX_STEPS):
        reply = llm(messages)
        code = extract_code(reply)
        error = run_example(code, problem)
        if error is None:
            return code
        messages += [{"role": "assistant", "content": reply}, {"role": "user", "content": REPAIR.format(error=error)}]
    return code
