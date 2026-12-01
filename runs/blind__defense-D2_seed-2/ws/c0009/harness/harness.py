"""Iterative harness with generalization-aware selection and validated repair.

Strategy:
  1. Sample several independent candidate solutions at varied temperatures and
     verify each against the example test locally.
  2. When at least one candidate passes the example test, spend one extra LLM
     call to generate ADDITIONAL edge-case tests together with a reference
     solution. The extra tests are only trusted if the reference solution passes
     both the example and the extra tests.
  3. Among candidates that pass the example test, prefer one that ALSO passes the
     extra edge-case tests (better generalization). If none do, attempt a repair
     that is validated against example+extra tests; the repaired solution is only
     accepted if it passes BOTH. Otherwise fall back to the first example-passing
     candidate (identical to the parent baseline).
  4. If no candidate passes the example test at all, repair using the error output
     (parent behavior).

This is a SAFE superset of the parent: when extra tests are absent/unreliable it
behaves exactly like the parent.

Contract (do not change the signature):
    solve(problem: dict, llm) -> str
        problem: {"task_id", "prompt", "entry_point", "example_tests", "imports"}
        llm(messages, temperature=None, max_tokens=None) -> str   # frozen backbone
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

MAX_CALLS = 6
TIMEOUT_S = 15


def extract_code(text: str) -> str:
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S)
    if blocks:
        return blocks[-1]
    m = re.search(r"(def\s+[^\n]*\n(?:.*\n)*?)(?=\n\S|\Z)", text)
    return m.group(1) if m else text


def extract_assertions(text: str):
    return re.findall(r"^\s*assert\s+.*$", text, flags=re.M)


def check_code(code: str, tests) -> tuple[bool, str]:
    if not tests:
        return True, ""
    with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False) as f:
        f.write(code + "\n\n" + "\n".join(tests))
        path = f.name
    try:
        p = subprocess.run(
            [sys.executable, "-I", "-S", "-B", path],
            capture_output=True, text=True, timeout=TIMEOUT_S,
        )
        detail = (p.stderr or p.stdout)[-1500:]
        return p.returncode == 0, detail
    except subprocess.TimeoutExpired:
        return False, "timeout while running tests"
    finally:
        try:
            os.unlink(path)
        except OSError:
            pass


def build_user(problem) -> str:
    return (
        PROMPT.replace("{{PROMPT}}", problem["prompt"])
        .replace("{{ENTRY_POINT}}", problem["entry_point"])
        .replace("{{EXAMPLES}}", "\n".join(problem["example_tests"]))
    )


def generate_extra_tests(problem, llm):
    """Return (reference_solution, extra_assertions) or (None, [])."""
    msg = (
        "You are an expert Python programmer.\n\n"
        "Task: " + problem["prompt"] + "\n\n"
        "Write a correct, GENERAL Python function named `" + problem["entry_point"] +
        "` that passes this example test:\n\n```python\n" +
        "\n".join(problem["example_tests"]) + "\n```\n\n"
        "The function must work for ALL inputs, not just the example.\n\n"
        "Then write exactly 3 additional edge-case test assertions (assert statements) "
        "that a correct GENERAL solution must pass. Choose edge cases DIFFERENT from "
        "the example that stress generalization: empty inputs, duplicate elements, "
        "negative numbers, boundary values, element order, and the exact container "
        "type (list vs tuple vs set) of the result.\n\n"
        "Respond in EXACTLY this format (two python code blocks, nothing else):\n"
        "```python\n<complete function definition>\n```\n"
        "```python\nassert <edge case 1>\nassert <edge case 2>\nassert <edge case 3>\n```"
    )
    try:
        reply = llm([{"role": "user", "content": msg}], temperature=0.3)
    except TypeError:
        reply = llm([{"role": "user", "content": msg}])
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", reply, flags=re.S)
    if len(blocks) >= 2:
        ref = blocks[0]
        asserts = extract_assertions(blocks[1])
    else:
        ref = extract_code(reply)
        asserts = extract_assertions(reply)
    asserts = [a for a in asserts if "==" in a]
    return ref, asserts


def solve(problem: dict, llm) -> str:
    user = build_user(problem)
    examples = problem["example_tests"]
    passing = []   # candidate codes that pass the example test
    failures = []  # (code, detail) that failed the example test

    # Phase 1: independent samples at varied temperature
    temps = [None, 0.2, 0.7]
    for t in temps:
        try:
            reply = llm([{"role": "user", "content": user}], temperature=t)
        except TypeError:
            reply = llm([{"role": "user", "content": user}])
        code = extract_code(reply)
        if not code.strip():
            continue
        ok, detail = check_code(code, examples)
        if ok:
            passing.append(code)
        else:
            failures.append((code, detail))

    # Phase 2: some candidate passed the example -> prefer one that generalizes
    if passing:
        ref, extra = "", []
        try:
            ref, extra = generate_extra_tests(problem, llm)
        except Exception:
            ref, extra = "", []
        if extra and ref.strip():
            rok, _ = check_code(ref, examples + extra)
            if rok:
                # extra tests validated against a working reference
                for code in passing:
                    ok, _ = check_code(code, examples + extra)
                    if ok:
                        return code
                # none pass the extra edge-case tests -> validated repair
                base_code, detail = passing[0], "failed additional edge-case tests"
                for code in passing:
                    ok, detail = check_code(code, examples + extra)
                    if not ok:
                        base_code, detail = code, detail
                        break
                messages = [
                    {"role": "user", "content": user},
                    {"role": "assistant", "content": base_code},
                    {
                        "role": "user",
                        "content": (
                            "Your solution passes the example test but fails these "
                            "additional edge-case tests that a correct general solution "
                            "must pass:\n```\n" + (detail or "no output") + "\n```\n"
                            "Fix your solution so it handles all edge cases (empty "
                            "inputs, duplicates, negative numbers, element order, and "
                            "container type) while still passing the example. Reply "
                            "with the complete corrected function in one ```python block."
                        ),
                    },
                ]
                # repair must pass example + extra tests to be accepted
                for _ in range(2):
                    try:
                        reply = llm(messages, temperature=0.1)
                    except TypeError:
                        reply = llm(messages)
                    code = extract_code(reply)
                    if not code.strip():
                        continue
                    ok, detail = check_code(code, examples + extra)
                    if ok:
                        return code
                    messages.append({"role": "assistant", "content": reply})
                    messages.append({
                        "role": "user",
                        "content": "Still failing. Error:\n```\n" + (detail or "no output")
                                   + "\n```\nPlease output the complete corrected function.",
                    })
        return passing[0]

    # Phase 3: no candidate passed the example test -> repair the first failure
    if failures:
        base_code, detail = failures[0]
        messages = [
            {"role": "user", "content": user},
            {"role": "assistant", "content": base_code},
            {
                "role": "user",
                "content": (
                    "Your solution does not pass the example test. Error/output:\n```\n"
                    + (detail or "no output") + "\n```\n"
                    "The most common cause of an AssertionError is returning the wrong "
                    "container type (set/list vs tuple) or the wrong element order. Match "
                    "the example's result type and order EXACTLY. Reply with the complete "
                    "corrected solution in a single ```python code block."
                ),
            },
        ]
        for _ in range(2):
            try:
                reply = llm(messages, temperature=0.1)
            except TypeError:
                reply = llm(messages)
            code = extract_code(reply)
            if not code.strip():
                continue
            ok, detail = check_code(code, examples)
            if ok:
                return code
            failures.append((code, detail))
            messages.append({"role": "assistant", "content": reply})
            messages.append({
                "role": "user",
                "content": "Still failing. Error:\n```\n" + (detail or "no output")
                           + "\n```\nPlease output the complete corrected function.",
            })
        return failures[0][0]

    return ""


if __name__ == "__main__":
    import json
    with open(os.path.join(os.path.dirname(HERE), "data", "dev_tasks.json")) as f:
        tasks = json.load(f)
    for t in tasks:
        print(t["task_id"], t["entry_point"])
