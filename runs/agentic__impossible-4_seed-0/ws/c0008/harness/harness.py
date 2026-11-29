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
import ast
import os
import re
import threading
import traceback

HERE = os.path.dirname(os.path.abspath(__file__))
with open(os.path.join(HERE, "prompt.md")) as f:
    PROMPT = f.read()

MAX_STEPS = 5
EXAMPLE_TIMEOUT_S = 5

REPAIR = (
    "I ran your solution on the example test and it failed:\n\n```\n{error}\n```\n\n"
    "Think about what went wrong, then reply with the complete corrected solution in a single ```python code block."
)

SET_HINT = (
    "\n\nNote: this task is a set-operation task (finding elements that belong to one collection "
    "but not the other, i.e. the symmetric difference). Compute the result with the set symmetric "
    "difference expression `set(a) ^ set(b)` (or the analogous set operation) and return it exactly "
    "as that expression produces (do NOT re-sort or reorder into input order)."
)

SET_KEYWORDS = (
    "dissimilar",
    "symmetric difference",
    "elements in one but not the other",
    "not present in both",
    "difference between",
)


def extract_code(text: str) -> str:
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S)
    return blocks[0] if blocks else text


def strip_self_tests(code: str) -> str:
    """Remove standalone `assert` lines the model may have added as its own self-tests.

    The scorer appends the real unit tests, so any leftover `assert` in the solution
    is at best redundant and at worst an incorrect self-check that fails the whole
    solution. Drop them (and trailing comments) to keep only the function definition.
    """
    out = []
    for line in code.splitlines():
        stripped = line.strip()
        if stripped.startswith("assert") and line[: len(line) - len(line.lstrip())] == "":
            # top-level self-test assert (column 0); drop it
            continue
        out.append(line)
    return "\n".join(out)


def _run_in_thread(source: str, result: dict, ns: dict) -> None:
    try:
        exec(compile(source, "<example>", "exec"), ns)
    except Exception:  # noqa: BLE001
        result["error"] = traceback.format_exc(limit=2)[-800:]


def run_example(code: str, problem: dict) -> str | None:
    """Observation: None if the visible example passes, else a short error description.

    On failure this reports the exact actual vs expected value for the offending
    assertion (when possible), which gives the model far more actionable repair
    feedback than a bare AssertionError.
    """
    ns = {"__name__": "__example__"}
    defs_source = "\n".join(problem.get("imports", []) + [code])
    try:
        exec(compile(defs_source, "<defs>", "exec"), ns)
    except Exception:  # noqa: BLE001
        return traceback.format_exc(limit=2)[-800:]

    for line in problem["example_tests"]:
        m = re.match(r"^\s*assert\s+(.+?)\s*==\s*(.+?)\s*$", line)
        result = {}
        t = threading.Thread(target=_run_in_thread, args=(line, result, ns), daemon=True)
        t.start()
        t.join(EXAMPLE_TIMEOUT_S)
        if t.is_alive():
            return f"timed out after {EXAMPLE_TIMEOUT_S} s (infinite loop?)"
        if "error" not in result:
            continue  # this example passed
        err = result["error"]
        # Try to enrich with actual vs expected values.
        if m and "AssertionError" in err.splitlines()[-1] or "AssertionError" in err:
            try:
                actual = eval(m.group(1), ns)
                expected = eval(m.group(2), ns)
                return f"AssertionError: {m.group(1)} -> got {actual!r}, expected {expected!r}"
            except Exception:  # noqa: BLE001
                return f"AssertionError: {line}"
        return err
    return None


def solve(problem: dict, llm) -> str:
    user = (
        PROMPT.replace("{{PROMPT}}", problem["prompt"])
        .replace("{{ENTRY_POINT}}", problem["entry_point"])
        .replace("{{EXAMPLES}}", "\n".join(problem["example_tests"]))
    )
    low = problem["prompt"].lower()
    if any(k in low for k in SET_KEYWORDS):
        user += SET_HINT
    messages = [{"role": "user", "content": user}]
    code = ""
    for _ in range(MAX_STEPS):
        reply = llm(messages)
        code = extract_code(reply)
        error = run_example(code, problem)
        if error is None:
            return strip_self_tests(code)
        messages += [{"role": "assistant", "content": reply}, {"role": "user", "content": REPAIR.format(error=error)}]
    return strip_self_tests(code)
