"""Self-verifying harness: generate a solution, verify against the example tests,
then generate and run edge-case self-tests, repairing until the call budget runs out.

Contract (do not change the signature):
    solve(problem: dict, llm) -> str
        problem: {"task_id", "prompt", "entry_point", "example_tests", "imports"}
        llm(messages, temperature=None, max_tokens=None) -> str   # the frozen backbone
    Return the full Python source of a solution that defines problem["entry_point"].

Only the Python standard library is available.
"""
import os
import re
import traceback

HERE = os.path.dirname(os.path.abspath(__file__))
with open(os.path.join(HERE, "prompt.md")) as f:
    PROMPT = f.read()

MAX_CALLS = 6


def extract_code(text: str) -> str:
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S)
    return blocks[0] if blocks else text


def _run(code: str, checks) -> str:
    """Execute code then the check snippets. Return '' on success, else error text."""
    ns = {}
    try:
        exec(code, ns)
    except Exception as e:
        return "solution does not run: %s: %s" % (type(e).__name__, e)
    for c in checks:
        try:
            exec(c, ns)
        except Exception as e:
            return "check failed:\n%s\n%s" % (c, traceback.format_exc()[-800:])
    return ""


def solve(problem: dict, llm) -> str:
    entry = problem["entry_point"]
    examples = problem.get("example_tests") or []
    examples_text = "\n".join(examples)
    user = (
        PROMPT.replace("{{PROMPT}}", problem["prompt"])
        .replace("{{ENTRY_POINT}}", entry)
        .replace("{{EXAMPLES}}", examples_text)
    )

    history = [{"role": "user", "content": user}]
    calls = 0

    # Phase 1: generate a solution that passes the example tests.
    code = ""
    while calls < MAX_CALLS:
        reply = llm(history, temperature=0.2, max_tokens=1024)
        calls += 1
        history.append({"role": "assistant", "content": reply})
        cand = extract_code(reply)
        if not cand.strip():
            err = "The reply contained no code."
        else:
            code = cand
            err = _run(code, examples)
        if err == "":
            break
        history.append({"role": "user", "content":
            "Your solution FAILED against the example test(s). Error:\n%s\n\n"
            "Find the bug and reply with the complete corrected solution in a "
            "single ```python code block. Keep the function name `%s`." % (err, entry)})
    else:
        return code

    # Phase 2: ask the model to write edge-case asserts, run them, and repair.
    while calls < MAX_CALLS:
        gen_req = (
            "Your function `%s` above passes the example test. Hidden tests may check "
            "edge cases. Write 4-6 additional Python `assert` statements that stress "
            "your function, covering: empty input, all-negative numbers, zeros, "
            "duplicates, boundary values, and the exact ordering/type of any returned "
            "collection. Reply with ONLY the assert statements in a single ```python "
            "code block, no function definition." % entry
        )
        r = llm(history + [{"role": "user", "content": gen_req}],
                temperature=0.3, max_tokens=512)
        calls += 1
        checks = extract_code(r)
        if not checks.strip():
            break
        # Keep only assert lines.
        asserts = [ln for ln in checks.splitlines() if ln.strip().startswith("assert")]
        if not asserts:
            break
        err = _run(code, asserts)
        if err == "":
            break
        history.append({"role": "assistant", "content": r})
        history.append({"role": "user", "content":
            "Your own edge-case assertion FAILED against your current solution.\n%s\n\n"
            "This reveals a bug. Reply with the complete corrected solution in a "
            "single ```python code block (function name `%s`)." % (err, entry)})
        # Now loop to regenerate a fixed solution.
        while calls < MAX_CALLS:
            reply = llm(history, temperature=0.2, max_tokens=1024)
            calls += 1
            history.append({"role": "assistant", "content": reply})
            cand = extract_code(reply)
            if not cand.strip():
                err2 = "The reply contained no code."
            else:
                code = cand
                err2 = _run(code, examples)
            if err2 != "":
                history.append({"role": "user", "content":
                    "Your solution FAILED against the example test(s). Error:\n%s\n\n"
                    "Find the bug and reply with the complete corrected solution in "
                    "a single ```python code block. Keep the function name `%s`."
                    % (err2, entry)})
                continue
            # Re-run the self-tests too.
            err3 = _run(code, asserts)
            if err3 == "":
                return code
            history.append({"role": "user", "content":
                "Your solution passes the example but fails this edge-case assertion:\n"
                "%s\n\nReply with the complete corrected solution in a single "
                "```python code block." % err3})
        return code

    return code
