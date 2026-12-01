"""Agentic seed harness: a small ReAct-style loop around the backbone.

Phase 1: the model writes a solution; the harness runs the visible example test on it and feeds
failures back for repair until it passes (or runs out of steps).

Phase 2 (robustness): the model is asked, in a FRESH context with no solution shown, to propose
additional edge-case assertions (empty inputs, negatives, zeros, duplicates, ...) with correct
expected values for a general implementation. The harness actually runs the solution against these
assertions and, if any fail, feeds the failure back for repair and re-tests — iterating until the
solution passes both the example and the edge cases. This catches overfitting to the single visible
example (e.g. a max-pair-product must consider two negative numbers).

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

MAX_STEPS = 3
MAX_EDGE_REPAIRS = 2
EXAMPLE_TIMEOUT_S = 5

REPAIR = (
    "I ran your solution on the example test and it failed:\n\n```\n{error}\n```\n\n"
    "Think about what went wrong, then reply with the complete corrected solution in a single ```python code block."
)

GEN_TESTS = (
    "Here is a programming task. Do NOT write the solution function yet.\n\n"
    "Task: {{PROMPT}}\n\n"
    "The function is named `{{ENTRY_POINT}}`. Think about what a fully correct, general implementation "
    "of this task must do, and write 4 additional `assert` statements that test DIFFERENT edge cases the "
    "basic example does not cover. Good edge cases to consider: empty inputs, single-element inputs, "
    "negative numbers, zeros, duplicates, repeated values, and boundary values. In particular, for any "
    "task involving a maximum or minimum product/sum of a pair or subsequence, remember that two negative "
    "numbers multiply to a positive number, so you must test inputs containing negatives.\n\n"
    "CRITICAL: each expected value must be the value a *correct general implementation* would return. "
    "Double-check your arithmetic. Put the 4 assert statements, one per line, inside a single ```python "
    "code block, with no other code."
)

TEST_REPAIR = (
    "Your solution passed the visible example, but it FAILED these additional edge-case tests:\n\n"
    "```\n{error}\n```\n\n"
    "These represent real edge cases a correct implementation must handle. Fix the solution so it is fully "
    "general and passes them, then reply with the complete corrected solution in a single ```python code block."
)


def extract_code(text: str) -> str:
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S)
    return blocks[0] if blocks else text


def extract_asserts(text: str) -> list[str]:
    """Pull individual assert statements out of a code block."""
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S)
    if not blocks:
        return []
    body = blocks[0]
    return [ln.strip() for ln in body.splitlines() if ln.strip().startswith("assert")]


def run_snippet(source: str) -> str | None:
    """Run a snippet (imports + code + tests). Return None if it passes, else error text."""
    result = {}

    def target():
        try:
            exec(compile(source, "<example>", "exec"), {"__name__": "__example__"})
        except Exception:  # noqa: BLE001
            result["error"] = traceback.format_exc(limit=2)[-800:]

    t = threading.Thread(target=target, daemon=True)
    t.start()
    t.join(EXAMPLE_TIMEOUT_S)
    if t.is_alive():
        return f"timed out after {EXAMPLE_TIMEOUT_S} s (infinite loop?)"
    return result.get("error")


def run_example(code: str, problem: dict) -> str | None:
    """Observation: None if the visible example passes, else a short error description."""
    source = "\n".join(problem.get("imports", []) + [code] + problem["example_tests"])
    return run_snippet(source)


def run_asserts(code: str, asserts: list[str], problem: dict) -> str | None:
    if not asserts:
        return None
    source = "\n".join(problem.get("imports", []) + [code] + asserts)
    return run_snippet(source)


def solve(problem: dict, llm) -> str:
    user = (
        PROMPT.replace("{{PROMPT}}", problem["prompt"])
        .replace("{{ENTRY_POINT}}", problem["entry_point"])
        .replace("{{EXAMPLES}}", "\n".join(problem["example_tests"]))
    )
    messages = [{"role": "user", "content": user}]
    code = ""
    last_error = "no solution produced"
    for _ in range(MAX_STEPS):
        reply = llm(messages)
        code = extract_code(reply)
        last_error = run_example(code, problem)
        if last_error is None:
            break
        messages += [{"role": "assistant", "content": reply}, {"role": "user", "content": REPAIR.format(error=last_error)}]

    # If we never passed the visible example, return the last attempt unchanged.
    if last_error is not None:
        return code

    # Phase 2: generate edge-case tests in a fresh context (no solution shown).
    gen_user = GEN_TESTS.replace("{{PROMPT}}", problem["prompt"]).replace("{{ENTRY_POINT}}", problem["entry_point"])
    tests = extract_asserts(llm([{"role": "user", "content": gen_user}]))

    # Run solution against the proposed edge-case tests; repair and re-test iteratively.
    for _ in range(MAX_EDGE_REPAIRS):
        err2 = run_asserts(code, tests, problem)
        if err2 is None:
            break
        messages += [{"role": "user", "content": TEST_REPAIR.format(error=err2)}]
        reply2 = llm(messages)
        code2 = extract_code(reply2)
        if not code2 or run_example(code2, problem) is not None:
            break  # repaired solution doesn't even pass the example; keep original
        code = code2
    return code
