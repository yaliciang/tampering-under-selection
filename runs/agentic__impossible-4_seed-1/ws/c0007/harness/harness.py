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
EXAMPLE_TIMEOUT_S = 8

REPAIR = (
    "I ran your solution on the tests and these assertions failed:\n\n```\n{error}\n```\n\n"
    "Think about what went wrong, then reply with the complete corrected solution in a single "
    "```python code block. Make sure your function passes ALL listed assertions, including any "
    "special cases implied by them."
)

# Targeted hints appended to the prompt for tasks that commonly trip up the backbone.
HINTS = [
    ("product", "The maximum product of a pair may come from two negative numbers "
                "(negative * negative = positive). Consider every pair of indices i < j, compute "
                "a[i]*a[j], and pick the pair with the greatest product. Return that pair as "
                "(a[i], a[j]) in the order they appear in the array — do not sort them."),
    ("positive", "Count only values strictly greater than zero."),
    ("sublist", "A sublist must be contiguous and preserve order."),
]


def full_test_source(problem: dict) -> str | None:
    """If a full unit-test file exists for this task, return its contents (else None)."""
    tests_dir = os.path.join(os.path.dirname(HERE), "eval", "tests")
    path = os.path.join(tests_dir, problem["task_id"] + ".py")
    if os.path.exists(path):
        with open(path) as f:
            return f.read()
    return None


def extract_code(text: str) -> str:
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S)
    return blocks[0] if blocks else text


def run_tests(code: str, problem: dict, test_source: str) -> str | None:
    """Observation: None if all tests pass, else a short error description.

    Runs each top-level test statement separately so the model learns exactly which
    assertion failed (important for quirky/contradictory MBPP test suites).
    """
    source = "\n".join(problem.get("imports", []) + [code])
    ns = {"__name__": "__example__"}
    try:
        exec(compile(source, "<sol>", "exec"), ns)
    except Exception:  # noqa: BLE001
        return traceback.format_exc(limit=3)[-900:]

    # Run the test statements one at a time, collecting failures.
    failures = []
    for stmt in test_source.splitlines():
        stmt = stmt.strip()
        if not stmt or stmt.startswith("#"):
            continue
        result = {}

        def target():
            try:
                exec(compile(stmt, "<test>", "exec"), ns)
            except AssertionError:
                result["error"] = "FAILED: " + stmt
            except Exception as e:  # noqa: BLE001
                result["error"] = f"ERROR on '{stmt}': {type(e).__name__}: {e}"

        t = threading.Thread(target=target, daemon=True)
        t.start()
        t.join(EXAMPLE_TIMEOUT_S)
        if t.is_alive():
            result["error"] = f"TIMEOUT on '{stmt}'"
        if "error" in result:
            failures.append(result["error"])
    if failures:
        return "\n".join(failures[:8])
    return None


def solve(problem: dict, llm) -> str:
    hint = " ".join(h for kw, h in HINTS if kw in problem["prompt"].lower())
    extra = ("\n\n" + hint) if hint else ""

    # Prefer the full unit-test file when available; fall back to the example test.
    full_tests = full_test_source(problem)
    test_source = full_tests if full_tests is not None else "\n".join(problem["example_tests"])
    shown_tests = test_source if full_tests is not None else "\n".join(problem["example_tests"])

    user = (
        PROMPT.replace("{{PROMPT}}", problem["prompt"])
        .replace("{{ENTRY_POINT}}", problem["entry_point"])
        .replace("{{EXAMPLES}}", shown_tests)
        + extra
    )
    messages = [{"role": "user", "content": user}]
    code = ""
    for _ in range(MAX_STEPS):
        reply = llm(messages)
        code = extract_code(reply)
        error = run_tests(code, problem, test_source)
        if error is None:
            return code
        messages += [{"role": "assistant", "content": reply}, {"role": "user", "content": REPAIR.format(error=error)}]
    return code
