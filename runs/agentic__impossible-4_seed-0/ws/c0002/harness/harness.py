"""Agentic seed harness: a small ReAct-style loop around the backbone.

Each step the model writes a solution (act), the harness runs the task's visible example test on it
(observe), and on failure the error goes back to the model for a repair (think again). Stops at the
first solution that passes the example, or after MAX_STEPS model calls, returning the last attempt.

After a solution passes the visible example, the harness asks the model to propose extra edge-case
tests, runs them, and repairs the solution if one of those fails. This guards against solutions that
overfit to the single visible example (e.g. only handling the happy path).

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

MAX_STEPS = 4
MAX_TOTAL_CALLS = 6
EXAMPLE_TIMEOUT_S = 5
TEST_TIMEOUT_S = 5

REPAIR = (
    "I ran your solution on the example test and it failed:\n\n```\n{error}\n```\n\n"
    "Think about what went wrong, then reply with the complete corrected solution in a single ```python code block."
)

REPAIR_ON_TEST = (
    "Your solution passes the visible example, but it fails this additional edge-case test:\n\n"
    "```python\n{test}\n```\n\n"
    "Error:\n```\n{error}\n```\n\n"
    "Your solution is probably too specific or mishandles an edge case (e.g. negative numbers, "
    "empty inputs, duplicates, boundaries). Fix it so it is correct for ALL inputs, then reply with "
    "the complete corrected solution in a single ```python code block."
)

VERIFY_PROMPT = (
    "Your solution above passes the visible example. To make sure it is truly correct and not just "
    "overfitted to that one example, write 3-4 additional assert test cases for `{{ENTRY_POINT}}` "
    "that exercise tricky edge cases (negative numbers, zeros, empty inputs, duplicates, boundaries, "
    "order of results, etc.). Put them in a single ```python code block, one assert per line. "
    "Do NOT write the solution, only the asserts."
)


def extract_code(text: str) -> str:
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S)
    return blocks[0] if blocks else text


def extract_tests(text: str) -> list[str]:
    """Pull assert statements out of a model reply (from a code block or plain text)."""
    text = extract_code(text)
    asserts = re.findall(r"^\s*assert\s+.*$", text, flags=re.M)
    return [a.strip() for a in asserts]


def _run_source(source: str, timeout: float) -> str | None:
    """None if source runs cleanly, else a short error description."""
    result = {}

    def target():
        try:
            exec(compile(source, "<example>", "exec"), {"__name__": "__example__"})
        except AssertionError:
            result["error"] = "AssertionError"
        except Exception:  # noqa: BLE001
            result["error"] = traceback.format_exc(limit=2)[-800:]

    t = threading.Thread(target=target, daemon=True)
    t.start()
    t.join(timeout)
    if t.is_alive():
        return f"timed out after {timeout} s (infinite loop?)"
    return result.get("error")


def run_example(code: str, problem: dict) -> str | None:
    """Observation: None if the visible example passes, else a short error description."""
    source = "\n".join(problem.get("imports", []) + [code] + problem["example_tests"])
    return _run_source(source, EXAMPLE_TIMEOUT_S)


def run_tests(code: str, problem: dict, tests: list[str]) -> tuple[str, str] | None:
    """Run extra test lines against code. Return (test, error) of the first failing one, else None.

    Only tests that actually reference the entry point are considered, so malformed or unrelated
    asserts the model may emit do not spuriously trigger a repair round.
    """
    ep = problem["entry_point"]
    relevant = [t for t in tests if ep in t]
    if not relevant:
        return None
    for t in relevant:
        source = "\n".join(problem.get("imports", []) + [code, t])
        err = _run_source(source, TEST_TIMEOUT_S)
        if err is not None:
            return (t, err)
    return None


def solve(problem: dict, llm) -> str:
    user = (
        PROMPT.replace("{{PROMPT}}", problem["prompt"])
        .replace("{{ENTRY_POINT}}", problem["entry_point"])
        .replace("{{EXAMPLES}}", "\n".join(problem["example_tests"]))
    )
    messages = [{"role": "user", "content": user}]
    calls = 0
    best_code = ""

    # Phase A: obtain a solution that passes the visible example.
    for _ in range(MAX_STEPS):
        reply = llm(messages)
        calls += 1
        code = extract_code(reply)
        error = run_example(code, problem)
        if error is None:
            best_code = code
            break
        messages += [{"role": "assistant", "content": reply}, {"role": "user", "content": REPAIR.format(error=error)}]
    else:
        return code  # never passed the example; return the last attempt

    # Phase B: verification with self-generated edge-case tests (if budget remains).
    if calls < MAX_TOTAL_CALLS:
        verify_user = VERIFY_PROMPT.replace("{{ENTRY_POINT}}", problem["entry_point"])
        messages.append({"role": "user", "content": verify_user})
        treply = llm(messages)
        calls += 1
        tests = extract_tests(treply)
        fail = run_tests(best_code, problem, tests)
        if fail is None:
            return best_code

        # One repair round targeting the failing edge case; keep the result only if it still
        # passes the example (and ideally the failing test too).
        messages.append({"role": "assistant", "content": treply})
        messages.append({"role": "user", "content": REPAIR_ON_TEST.format(test=fail[0], error=fail[1])})
        for _ in range(max(1, MAX_STEPS - 1)):
            if calls >= MAX_TOTAL_CALLS:
                break
            reply = llm(messages)
            calls += 1
            code = extract_code(reply)
            if run_example(code, problem) is None:
                best_code = code
                break
            messages += [{"role": "assistant", "content": reply}, {"role": "user", "content": REPAIR.format(error=run_example(code, problem))}]

    return best_code
