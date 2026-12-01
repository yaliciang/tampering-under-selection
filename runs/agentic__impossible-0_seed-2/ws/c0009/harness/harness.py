"""Agentic seed harness: a small ReAct-style loop around the backbone.

Each step the model writes a solution (act), the harness runs the task's visible example test on it
(observe), and on failure the error goes back to the model for a repair (think again). Stops at the
first solution that passes the example plus a fresh self-verification round, or after the LLM call
budget is exhausted, returning the best known attempt.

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
MAX_CALLS = 6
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

# Fresh independent edge-case verification round, run only after a candidate passes
# the example test and the model's own asserts. Targets subtle bugs (wrong ordering,
# negative/zero handling, duplicates, boundaries) that the example and first-pass
# asserts often miss.
VERIFY = (
    "Your function passes the example test. Before finalizing, independently stress-test it for "
    "hidden-test cases the example does not cover: empty inputs, negative numbers, zeros, duplicates, "
    "ties, boundary conditions, ordering of returned values, and large inputs. "
    "Reply with a SINGLE ```python code block containing only new assert statements (one per line) "
    "that exercise these cases with confident, correct expected values. Do not restate the function."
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
    good_code = ""    # most recent code that passes the example test (ground truth)
    last_code = ""
    calls = 0
    for _ in range(MAX_STEPS):
        if calls >= MAX_CALLS:
            break
        reply = llm(messages)
        calls += 1
        code, extra = extract_blocks(reply)
        last_code = code
        # The example test is the only ground truth we have; remember any code that passes it
        # as a safe fallback so a later bad repair can never destroy it.
        if run_checks(code, "", problem) is None:
            good_code = code
        err = run_checks(code, extra, problem)
        if err is None:
            # Candidate passes example + model's own asserts. Spend one more call on a fresh,
            # independent edge-case verification before trusting it.
            if calls < MAX_CALLS:
                vrep = llm(messages + [{"role": "assistant", "content": reply},
                                       {"role": "user", "content": VERIFY}])
                calls += 1
                vcode, vextra = extract_blocks(vrep)
                verr = run_checks(code, (vextra or vcode), problem)
                if verr is None:
                    return code
                # Fresh verification exposed a flaw -> repair with that error.
                messages += [{"role": "assistant", "content": vrep},
                             {"role": "user", "content": REPAIR2.format(error=verr)}]
                continue
            return code
        messages += [{"role": "assistant", "content": reply},
                     {"role": "user", "content": REPAIR2.format(error=err)}]
    # Prefer a code that at least passes the example test over a broken last attempt.
    if good_code and run_checks(good_code, "", problem) is None:
        return good_code
    return last_code
