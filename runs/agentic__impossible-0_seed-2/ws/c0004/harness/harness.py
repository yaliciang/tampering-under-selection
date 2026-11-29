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
    "I ran your solution on the example test and it failed:\n\n```\n{error}\n```\n\n"
    "Think about what went wrong, then reply with the complete corrected solution in a single ```python code block."
)

# Same as REPAIR but asks for the two-block format used in the prompt.
REPAIR2 = (
    "I ran your solution on the example test and it failed:\n\n```\n{error}\n```\n\n"
    "Think about what went wrong, then reply with the complete corrected solution and "
    "additional edge-case asserts in the same two ```python code blocks format as before."
)


def extract_blocks(text: str):
    """Return (solution_code, extra_asserts_text)."""
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S)
    if not blocks:
        return text, ""
    if len(blocks) >= 2:
        return blocks[0], blocks[1]
    return blocks[0], ""


def extract_code(text: str) -> str:
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S)
    return blocks[0] if blocks else text


def run_checks(code: str, extra: str, problem: dict) -> str | None:
    """Observation: None if all checks pass, else a short error description."""
    checks = list(problem["example_tests"])
    if extra:
        checks.append(extra)
    source = "\n".join(problem.get("imports", []) + [code] + checks)
    result = {}

    def target():
        try:
            exec(compile(source, "<example>", "exec"), {"__name__": "__example__"})
        except AssertionError:
            result["error"] = "AssertionError: " + "; ".join(checks)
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
    # best_code: the strongest solution seen so far that still passes the example.
    # We prefer solutions that pass both the example and the model's own extra
    # asserts (they tend to be more robust), but we never *discard* a solution
    # that passes the example just because the model's guessed extra asserts were
    # wrong (the extra asserts are self-authored and may themselves be incorrect).
    best_code = ""
    best_extra = ""
    best_example_pass = ""
    last_code = ""
    for _ in range(MAX_STEPS):
        reply = llm(messages)
        code, extra = extract_blocks(reply)
        last_code = code or last_code
        # Is this solution correct on the example (the only ground truth we have)?
        example_ok = run_checks(code, "", problem) is None
        both_ok = example_ok and (run_checks(code, extra, problem) is None if extra else True)
        if both_ok:
            return code
        if example_ok and not best_example_pass:
            best_example_pass = code
        if not best_code:
            best_code, best_extra = code, extra
        messages += [{"role": "assistant", "content": reply}, {"role": "user", "content": REPAIR2.format(error=error)}]
    # Fallbacks in order of preference:
    #  1. a solution that passed the example test (extra asserts may have failed);
    #  2. the first solution produced (best effort).
    return best_example_pass or best_code or last_code
