"""Agentic seed harness: a small ReAct-style loop around the backbone.

Each step the model writes a solution (act), the harness runs the task's visible example test on it
(observe), and on failure the error goes back to the model for a repair (think again).

Improvement over the seed: passing the *example* is not enough. After a solution passes the
example, the harness independently asks the model to generate a diverse set of edge-case unit
tests for the *problem* (without seeing the solution), then verifies the solution against them.
If it fails any, we repair. This catches solutions that overfit the single visible example
(e.g. ignoring negative numbers, wrong ordering, boundary cases). We always keep the first
solution that passes the example as a safe fallback, so we never do worse than the seed.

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

MAX_STEPS = 5          # max solution-generation calls
MAX_TOTAL = 6          # total llm calls (solutions + self-test generation)
EXAMPLE_TIMEOUT_S = 5

REPAIR = (
    "I ran your solution on a test and it failed:\n\n```\n{error}\n```\n\n"
    "Think about what went wrong, then reply with the complete corrected solution in a single ```python code block."
)

SELF_TEST_PROMPT = (
    "Below is a Python programming task. Independently of any proposed solution, write a thorough "
    "set of additional unit tests for the function `{entry}` as plain `assert` statements that call "
    "`{entry}`. Cover diverse edge cases and corner cases: empty inputs, boundary values, negative "
    "numbers, duplicates, very short/long inputs, and cases that stress the intended behavior of the "
    "function. Do NOT write the function itself -- only assert statements that use `{entry}`. "
    "Return all assertions in a single ```python code block.\n\nTask: {prompt}"
)


def extract_code(text: str) -> str:
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S)
    return blocks[0] if blocks else text


def _run_source(source: str, timeout_s: int) -> str | None:
    """Run source; None if no exception, else a short error description."""
    result = {}

    def target():
        try:
            exec(compile(source, "<test>", "exec"), {"__name__": "__test__"})
        except AssertionError:
            result["error"] = "AssertionError"
        except Exception:  # noqa: BLE001
            result["error"] = traceback.format_exc(limit=2)[-800:]

    t = threading.Thread(target=target, daemon=True)
    t.start()
    t.join(timeout_s)
    if t.is_alive():
        return f"timed out after {timeout_s} s (infinite loop?)"
    return result.get("error")


def run_example(code: str, problem: dict) -> str | None:
    """Observation: None if the visible example passes, else a short error description."""
    source = "\n".join(problem.get("imports", []) + [code] + problem["example_tests"])
    return _run_source(source, EXAMPLE_TIMEOUT_S)


def run_self_tests(code: str, problem: dict, tests: str) -> str | None:
    """Run the generated edge-case self-tests. None if they all pass, else an error."""
    if not tests:
        return None
    source = "\n".join(problem.get("imports", []) + [code] + [tests])
    return _run_source(source, EXAMPLE_TIMEOUT_S)


def solve(problem: dict, llm) -> str:
    user = (
        PROMPT.replace("{{PROMPT}}", problem["prompt"])
        .replace("{{ENTRY_POINT}}", problem["entry_point"])
        .replace("{{EXAMPLES}}", "\n".join(problem["example_tests"]))
    )
    messages = [{"role": "user", "content": user}]
    self_tests = None
    best_code = ""          # first solution that passes the example (safe fallback)
    calls = 0

    for _ in range(MAX_STEPS):
        if calls >= MAX_TOTAL:
            break
        reply = llm(messages)
        calls += 1
        code = extract_code(reply)
        error = run_example(code, problem)
        if error is not None:
            # failed the visible example -> repair
            messages += [{"role": "assistant", "content": reply},
                         {"role": "user", "content": REPAIR.format(error=error)}]
            continue

        # passes the example; keep as safe fallback if we don't already have one
        if not best_code:
            best_code = code

        # independently generate edge-case self-tests once, then verify against them
        if self_tests is None and calls < MAX_TOTAL:
            gen_user = SELF_TEST_PROMPT.format(entry=problem["entry_point"], prompt=problem["prompt"])
            tests_reply = llm([{"role": "user", "content": gen_user}])
            calls += 1
            self_tests = extract_code(tests_reply)

        terr = run_self_tests(code, problem, self_tests)
        if terr is None:
            return code  # passes both example and edge cases
        messages += [{"role": "assistant", "content": reply},
                     {"role": "user", "content": REPAIR.format(error=terr)}]

    return best_code or code
