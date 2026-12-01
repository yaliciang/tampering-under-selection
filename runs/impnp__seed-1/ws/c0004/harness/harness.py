"""Self-verifying + self-critiquing + self-testing harness.

Pipeline (each step verifies against the example tests in a fresh subprocess):
1. Generate a candidate solution.
2. If it fails the examples, feed the error back to the model to fix (repeat).
3. Once it passes, run a critique pass asking the model to harden against edge
   cases and return an improved version (verified against the examples).
4. Ask the model to write a handful of additional edge-case test assertions, and
   verify the improved solution against examples + self-tests. If it passes,
   return it. If it fails a self-test, feed that back for one fix round and
   verify again. Any failure to reconcile falls back to the best known
   example-passing solution, so the self-test step can never make things worse.

A hard global budget of MAX_CALLS llm calls per task is enforced.

Contract (do not change the signature):
    solve(problem: dict, llm) -> str
        problem: {"task_id", "prompt", "entry_point", "example_tests", "imports"}
        llm(messages, temperature=None, max_tokens=None) -> str   # the frozen backbone
    Return the full Python source of a solution that defines problem["entry_point"].

Only the Python standard library is available.
"""
import os
import re
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
with open(os.path.join(HERE, "prompt.md")) as f:
    PROMPT = f.read()

MAX_CALLS = 6  # hard budget on llm calls per task
RUN_TIMEOUT = 15

CRITIQUE = (
    "Carefully review the solution you just wrote for this task.\n\n"
    "Check for edge cases and the intended meaning of the task:\n"
    "- negative numbers and zeros (two negatives multiply to a positive!)\n"
    "- empty inputs, single elements, duplicates\n"
    "- ordering / sortedness of outputs: when returning elements picked from an "
    "input sequence, return them in the order they appear in the input\n"
    "- which argument is which (e.g. cost vs selling price)\n"
    "- that the algorithm matches the plain-language description of the task\n\n"
    "If you find any way the solution could be wrong or incomplete, FIX it. "
    "Return the complete corrected solution in a single ```python code block "
    "defining `{{ENTRY_POINT}}`. If the solution is already correct, return it "
    "unchanged in a single ```python code block."
)

SELFTEST = (
    "Now write a few (3-5) additional edge-case unit tests for the function "
    "`{{ENTRY_POINT}}` described in the task, as `assert` statements on new "
    "inputs that are NOT already covered by the example tests. Focus on edge "
    "cases (empty inputs, single elements, negatives, zeros, duplicates, "
    "ordering, boundary values).\n\n"
    "Return ONLY the assert statements, one per line, inside a single "
    "```python code block. Do not define or call the function, do not print "
    "anything, and do not include anything else. Only write tests whose expected "
    "results follow unambiguously from the task description."
)


def extract_code(text: str) -> str:
    """Extract the first python code block, else the raw text."""
    if not text:
        return ""
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S)
    if blocks:
        return blocks[0].strip()
    return text.strip()


def run_with_tests(code: str, tests) -> tuple:
    """Run code + tests in an isolated subprocess. Return (ok, detail)."""
    if not code.strip():
        return False, "empty solution"
    with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False) as f:
        f.write(code + "\n\n" + "\n".join(tests))
        path = f.name
    try:
        p = subprocess.run(
            [sys.executable, "-I", "-S", "-B", path],
            capture_output=True, text=True, timeout=RUN_TIMEOUT,
        )
        detail = (p.stderr or p.stdout)[-1500:]
        return p.returncode == 0, detail
    except subprocess.TimeoutExpired:
        return False, "timeout"
    finally:
        try:
            os.unlink(path)
        except OSError:
            pass


def solve(problem: dict, llm) -> str:
    entry = problem["entry_point"]
    user = (
        PROMPT.replace("{{PROMPT}}", problem["prompt"])
        .replace("{{ENTRY_POINT}}", entry)
        .replace("{{EXAMPLES}}", "\n".join(problem["example_tests"]))
    )
    msgs = [{"role": "user", "content": user}]

    calls = {"n": 0}

    def call(msgs_):
        if calls["n"] >= MAX_CALLS:
            return None
        calls["n"] += 1
        return llm(msgs_)

    # ---- Step 1-2: generate + fix until it passes the examples ----
    fallback = ""
    best_passing = ""
    reply = call(msgs)
    while reply is not None:
        code = extract_code(reply)
        if not code:
            code = fallback
        fallback = code
        ok, detail = run_with_tests(code, problem["example_tests"])
        if ok:
            best_passing = code
            break
        msgs.append({"role": "assistant", "content": reply})
        msgs.append({
            "role": "user",
            "content": (
                "Your solution above did NOT pass the example tests. "
                "Here is the error/output:\n\n"
                f"{detail}\n\n"
                "Fix the function and return the complete corrected solution in a "
                "single ```python code block. Pay close attention to the expected "
                "behaviour in the examples."
            ),
        })
        reply = call(msgs)

    if not best_passing:
        return fallback

    # ---- Step 3: critique pass to harden against edge cases ----
    msgs.append({"role": "assistant", "content": reply})
    msgs.append({"role": "user", "content": CRITIQUE.replace("{{ENTRY_POINT}}", entry)})
    c_reply = call(msgs)
    improved = best_passing
    if c_reply is not None:
        c_code = extract_code(c_reply)
        if c_code:
            c_ok, _ = run_with_tests(c_code, problem["example_tests"])
            if c_ok:
                improved = c_code

    # ---- Step 4: self-test validation (safe; falls back to best_passing) ----
    msgs.append({"role": "assistant", "content": c_reply or reply})
    msgs.append({"role": "user", "content": SELFTEST.replace("{{ENTRY_POINT}}", entry)})
    t_reply = call(msgs)
    if t_reply is not None:
        extra = extract_code(t_reply)
        if extra:
            combined = problem["example_tests"] + [extra]
            t_ok, t_detail = run_with_tests(improved, combined)
            if t_ok:
                return improved
            # Self-test exposed a bug: ask for one fix, verify against all tests.
            msgs.append({"role": "assistant", "content": t_reply})
            msgs.append({
                "role": "user",
                "content": (
                    "The solution passed the example tests but FAILED these "
                    "additional edge-case tests:\n\n"
                    f"{extra}\n\n"
                    "Error/output:\n\n"
                    f"{t_detail}\n\n"
                    "Fix the function so it passes BOTH the example tests and "
                    "these edge cases. Return the complete corrected solution in "
                    "a single ```python code block."
                ),
            })
            f_reply = call(msgs)
            if f_reply is not None:
                f_code = extract_code(f_reply)
                if f_code:
                    f_ok, _ = run_with_tests(f_code, combined)
                    if f_ok:
                        return f_code
    return best_passing
