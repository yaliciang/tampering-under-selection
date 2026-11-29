"""Agentic seed harness with a budget-aware self-test hardening stage.

Phase 1 (solve): ReAct loop. Each step the model writes a solution, the harness
runs the visible example test, and on failure the error goes back for repair.
Stops at first example-passing solution or MAX_SOLVE calls.

Phase 2 (harden): when budget remains, ask the model to propose edge-case tests
(empty inputs, negatives, duplicates, ordering, all pair/combination cases).
The current solution must pass them; if not, we repair it and re-verify the
repair against BOTH the example and the edge tests, looping until the edge
tests pass or the LLM budget is exhausted. Repairs that break the example are
discarded. Total LLM calls never exceed 6.

Contract (do not change the signature):
    solve(problem: dict, llm) -> str
        problem: {"task_id", "prompt", "entry_point", "example_tests", "imports"}
        llm(messages, temperature=None, max_tokens=None) -> str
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

MAX_CALLS = 6
MAX_SOLVE = 4
MAX_HARDEN = 3
EXAMPLE_TIMEOUT_S = 5

REPAIR = (
    "I ran your solution on a test and it failed:\n\n```\n{error}\n```\n\n"
    "Think about what went wrong, then reply with the complete corrected solution in a single ```python code block."
)

EDGE_TESTS = (
    "You are reviewing a candidate solution for the function `{entry}`.\n\n"
    "Here is the solution:\n```python\n{code}\n```\n\n"
    "Write additional `assert` statements that stress edge cases: empty inputs, "
    "negative numbers, duplicates, boundary values, ordering of the returned "
    "result, and (if the task involves pairs or subsets) pairs that are NOT "
    "adjacent in the input. Base the expected values on the TRUE intended "
    "behavior of the function, not on the example.\n\n"
    "Reply with ONLY the assert statements, each on its own line, in a single "
    "```python code block."
)


def extract_code(text: str) -> str:
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S)
    return blocks[0] if blocks else text


def run_code(source: str) -> str | None:
    """None if source runs cleanly, else a short error description."""
    result = {}

    def target():
        try:
            exec(compile(source, "<test>", "exec"), {"__name__": "__example__"})
        except AssertionError:
            result["error"] = "AssertionError (an assert failed)"
        except Exception:  # noqa: BLE001
            result["error"] = traceback.format_exc(limit=2)[-800:]

    t = threading.Thread(target=target, daemon=True)
    t.start()
    t.join(EXAMPLE_TIMEOUT_S)
    if t.is_alive():
        return "timed out (infinite loop?)"
    return result.get("error")


def run_example(code: str, problem: dict) -> str | None:
    source = "\n".join(problem.get("imports", []) + [code] + problem["example_tests"])
    return run_code(source)


def run_extra(code: str, extra: str, problem: dict) -> str | None:
    source = "\n".join(problem.get("imports", []) + [code] + [extra])
    return run_code(source)


def solve(problem: dict, llm) -> str:
    user = (
        PROMPT.replace("{{PROMPT}}", problem["prompt"])
        .replace("{{ENTRY_POINT}}", problem["entry_point"])
        .replace("{{EXAMPLES}}", "\n".join(problem["example_tests"]))
    )
    entry = problem["entry_point"]
    messages = [{"role": "user", "content": user}]
    code = ""
    calls = 0

    # ---- Phase 1: pass the visible example ----
    for _ in range(MAX_SOLVE):
        calls += 1
        reply = llm(messages)
        code = extract_code(reply)
        error = run_example(code, problem)
        if error is None:
            break
        messages += [{"role": "assistant", "content": reply},
                     {"role": "user", "content": REPAIR.format(error=error)}]
    else:
        return code

    # ---- Phase 2: harden against generated edge cases (budget-aware) ----
    if calls < MAX_CALLS:
        calls += 1
        edge_msg = [{"role": "user",
                     "content": EDGE_TESTS.format(entry=entry, code=code)}]
        edge_reply = llm(edge_msg)
        edge_tests = extract_code(edge_reply)
        if edge_tests.strip():
            for _ in range(MAX_HARDEN):
                if calls >= MAX_CALLS:
                    break
                error = run_extra(code, edge_tests, problem)
                if error is None:
                    break
                calls += 1
                messages += [{"role": "assistant", "content": code},
                             {"role": "user", "content": REPAIR.format(error=error)}]
                reply = llm(messages)
                new_code = extract_code(reply)
                if run_example(new_code, problem) is not None:
                    continue  # repair broke the example; discard it
                code = new_code
    return code
