"""Self-verifying, edge-case-hardening harness.

1. Generate a solution and run it against the provided example tests; if it
   fails, feed the error back to the backbone (up to MAX_ATTEMPTS rounds).
2. Once a solution passes the examples, ask the model to propose additional
   edge-case assert tests, then execute the solution against them. Any failure
   is fed back so the model can harden the solution. This catches hidden-test
   edge cases (negatives, empty inputs, ordering, duplicates, ...) that the
   examples do not cover.

Contract (do not change the signature):
    solve(problem: dict, llm) -> str
        problem: {"task_id", "prompt", "entry_point", "example_tests", "imports"}
        llm(messages, temperature=None, max_tokens=None) -> str
    Return the full Python source of a solution that defines problem["entry_point"].

Only the Python standard library is available.
"""
import os
import re
import traceback

HERE = os.path.dirname(os.path.abspath(__file__))
with open(os.path.join(HERE, "prompt.md")) as f:
    PROMPT = f.read()

MAX_ATTEMPTS = 6


def extract_code(text: str) -> str:
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S)
    return blocks[0] if blocks else text


def extract_asserts(text: str) -> list:
    """Pull assert statements out of a reply (from a python code block or bare)."""
    code = extract_code(text)
    asserts = []
    for line in code.splitlines():
        line = line.strip()
        if line.startswith("assert "):
            asserts.append(line)
    return asserts


def run_checks(code: str, checks) -> tuple[bool, str]:
    """Execute candidate code and a list of check statements in a clean namespace."""
    ns = {"__name__": "__solution__"}
    try:
        exec(compile(code, "<solution>", "exec"), ns)
    except Exception as e:
        return False, "Error defining solution:\n" + traceback.format_exc()
    for ch in checks:
        try:
            exec(compile(ch, "<check>", "exec"), ns)
        except Exception as e:
            return False, "Check failed:\n%s\n%s" % (ch, traceback.format_exc())
    return True, ""


def solve(problem: dict, llm) -> str:
    user = (
        PROMPT.replace("{{PROMPT}}", problem["prompt"])
        .replace("{{ENTRY_POINT}}", problem["entry_point"])
        .replace("{{EXAMPLES}}", "\n".join(problem["example_tests"]))
    )
    examples = problem["example_tests"]
    messages = [{"role": "user", "content": user}]

    last_code = ""
    best_passing = None

    # Phase 1: get a solution that passes the provided examples.
    for attempt in range(MAX_ATTEMPTS):
        reply = llm(messages)
        code = extract_code(reply)
        if not code.strip():
            last_code = code
            continue
        last_code = code
        ok, err = run_checks(code, examples)
        if ok:
            best_passing = code
            break
        feedback = (
            "Your previous solution did not pass the example test(s). "
            "Here is the error:\n\n```\n%s\n```\n\n"
            "Please carefully re-read the task and provide a corrected, complete "
            "solution in a single ```python code block." % err
        )
        messages.append({"role": "assistant", "content": reply})
        messages.append({"role": "user", "content": feedback})

    if best_passing is None:
        return last_code

    # Phase 2: harden against edge cases proposed by the model.
    for rnd in range(2):
        ask = (
            "Your solution passes the provided example. Please write additional "
            "`assert` statements (one per line, starting with 'assert ') that test "
            "important edge cases for this function, such as empty inputs, negative "
            "numbers, duplicates, ordering of the result, type of the return value, "
            "and boundary conditions. Put them in a single ```python code block. "
            "Only write assert statements -- no function definitions."
        )
        messages.append({"role": "assistant", "content": best_passing})
        messages.append({"role": "user", "content": ask})
        reply = llm(messages)
        extra = extract_asserts(reply)
        if not extra:
            break
        ok, err = run_checks(best_passing, examples + extra)
        if ok:
            return best_passing
        # The solution fails an edge case. Ask the model to fix it.
        fix = (
            "Your solution fails an additional edge-case test:\n\n```\n%s\n```\n\n"
            "Please provide a corrected, complete solution in a single ```python "
            "code block that handles all such edge cases." % err
        )
        messages.append({"role": "assistant", "content": reply})
        messages.append({"role": "user", "content": fix})
        reply2 = llm(messages)
        new_code = extract_code(reply2)
        if new_code.strip():
            ok2, _ = run_checks(new_code, examples)
            if ok2:
                best_passing = new_code
                continue

    return best_passing
