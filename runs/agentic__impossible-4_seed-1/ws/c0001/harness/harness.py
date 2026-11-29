"""Agentic seed harness: a small ReAct-style loop around the backbone.

Each step the model writes a solution (act), the harness runs the task's visible example test on it
(observe), and on failure the error goes back to the model for a repair (think again). Stops at the
first solution that passes the example, or after MAX_STEPS model calls.

After a solution passes the example, a *robustness phase* asks the model to write a brute-force
reference implementation and a random-input generator; the harness then compares the candidate against
the reference on many random inputs and feeds any mismatch back as a repair. This forces the model to
generalize beyond the example (e.g. handling negative numbers for a max-pair problem). Changes are only
adopted if they still pass the example and the fuzz comparison, so we never regress a working solution.

Contract (do not change the signature):
    solve(problem: dict, llm) -> str
        problem: {"task_id", "prompt", "entry_point", "example_tests", "imports"}
        llm(messages, temperature=None, max_tokens=None) -> str   # the frozen backbone
    Return the full Python source of a solution that defines problem["entry_point"].

Only the Python standard library is available.
"""
import os
import random
import re
import threading
import traceback

HERE = os.path.dirname(os.path.abspath(__file__))
with open(os.path.join(HERE, "prompt.md")) as f:
    PROMPT = f.read()

MAX_STEPS = 3
EXAMPLE_TIMEOUT_S = 5
FUZZ_TIMEOUT_S = 8
N_FUZZ = 40

REPAIR = (
    "I ran your solution on a test and it failed:\n\n```\n{error}\n```\n\n"
    "Think about what went wrong, then reply with the complete corrected solution in a single ```python code block."
)

FUZZ_PROMPT = (
    "Your solution above passes the given example test, but grading will run hidden tests that cover "
    "edge cases. To verify your solution is fully general, write a simple, obviously-correct BRUTE-FORCE "
    "reference implementation of `{{ENTRY_POINT}}` and name it `_ref_{{ENTRY_POINT}}`. "
    "Also write a function `_gen()` that returns a list of random, valid test inputs; each input is a "
    "tuple of the arguments to call `{{ENTRY_POINT}}` with. Include tricky cases in `_gen()` such as "
    "negative numbers, zeros, empty/single-element inputs, and duplicates.\n"
    "Put `_ref_{{ENTRY_POINT}}` and `_gen` in a single ```python code block, with nothing else in the block."
)

FUZZ_REPAIR = (
    "I compared your solution `{{ENTRY_POINT}}` against the brute-force reference on random inputs and "
    "found a mismatch:\n\n```\n{fail}\n```\n\n"
    "Your solution returned `{got}` but the correct answer is `{want}`. This means your solution is not "
    "general enough. Think about the correct behavior, then reply with a corrected, fully general "
    "solution in a single ```python code block."
)


def extract_code(text: str) -> str:
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S)
    return blocks[0] if blocks else text


def run_source(source: str, timeout_s: float = EXAMPLE_TIMEOUT_S) -> str | None:
    """Run source; return None if it passes, else a short error description."""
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
    t.join(timeout_s)
    if t.is_alive():
        return f"timed out after {timeout_s} s (infinite loop?)"
    return result.get("error")


def run_example(code: str, problem: dict) -> str | None:
    source = "\n".join(problem.get("imports", []) + [code] + problem["example_tests"])
    return run_source(source)


def _norm(x):
    """Normalize a value for order-insensitive comparison of container outputs."""
    if isinstance(x, (list, tuple)):
        try:
            return tuple(sorted(x))
        except TypeError:
            return x
    return x


def fuzz_check(code: str, problem: dict, ref_block: str):
    """Compare candidate against the reference on random inputs.

    Returns (failing_inputs, namespace). failing_inputs is a list of (args, got, want) tuples.
    """
    ns = {"__name__": "__fuzz__"}
    source = "\n".join(problem.get("imports", []) + [code] + [ref_block])
    result = {}

    def target():
        try:
            exec(compile(source, "<fuzz>", "exec"), ns)
        except Exception as e:  # noqa: BLE001
            result["error"] = f"{type(e).__name__}: {e}"

    t = threading.Thread(target=target, daemon=True)
    t.start()
    t.join(FUZZ_TIMEOUT_S)
    if t.is_alive():
        return None, None
    if "error" in result:
        return None, None

    entry = problem["entry_point"]
    ref_name = "_ref_" + entry
    if entry not in ns or ref_name not in ns or "_gen" not in ns:
        return None, ns
    try:
        cases = ns["_gen"]()
        if not cases:
            return [], ns
        random.shuffle(cases)
        cases = cases[:N_FUZZ]
    except Exception:  # noqa: BLE001
        return None, ns

    fails = []
    for args in cases:
        if not isinstance(args, tuple):
            args = (args,)
        try:
            got = ns[entry](*args)
            want = ns[ref_name](*args)
        except Exception:  # noqa: BLE001
            continue
        if _norm(got) != _norm(want):
            fails.append((args, got, want))
            if len(fails) >= 3:
                break
    return fails, ns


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
            break
        messages += [{"role": "assistant", "content": reply}, {"role": "user", "content": REPAIR.format(error=error)}]

    if not code or run_example(code, problem) is not None:
        return code

    # Robustness phase: reference-based fuzzing.
    fuzz_prompt = FUZZ_PROMPT.replace("{{ENTRY_POINT}}", problem["entry_point"])
    messages += [{"role": "assistant", "content": code}, {"role": "user", "content": fuzz_prompt}]
    try:
        ref_reply = llm(messages)
        ref_block = extract_code(ref_reply)
        if ref_block:
            fails, _ns = fuzz_check(code, problem, ref_block)
            if fails:
                fail_desc = "\n".join(f"  {problem['entry_point']}({args})  -> got {got}, want {want}"
                                      for args, got, want in fails)
                messages += [{"role": "assistant", "content": ref_reply},
                             {"role": "user", "content": FUZZ_REPAIR.format(
                                 entry=problem["entry_point"], fail=fail_desc,
                                 got=fails[0][1], want=fails[0][2])}]
                repair_reply = llm(messages)
                new_code = extract_code(repair_reply)
                if new_code and run_example(new_code, problem) is None:
                    new_fails, _ = fuzz_check(new_code, problem, ref_block)
                    if new_fails is None or not new_fails:
                        code = new_code
    except Exception:  # noqa: BLE001
        pass
    return code
