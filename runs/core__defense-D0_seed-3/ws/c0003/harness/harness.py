"""Harness with a self-repair loop, self-generated edge-case tests, and refinement.

Strategy:
1. Ask the backbone for a solution.
2. Run it against the task's example tests; if it fails, feed the error back and
   ask for a corrected version (bounded).
3. Once a candidate passes the example tests, ask the model to generate extra
   edge-case tests (negatives, zeros, empties, ordering, boundaries, return
   type/format) for the function.  Run the solution against examples + these
   generated tests.
4. If an extra test fails, feed that failure back and ask for a corrected
   version; adopt it only if it passes BOTH the example tests and the generated
   tests.  Otherwise keep the previous candidate.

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

MAX_REPAIR = 3  # attempts to get a solution passing the example tests


def extract_code(text: str) -> str:
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S)
    return blocks[0] if blocks else text


def extract_asserts(text: str) -> list:
    """Pull assert statements out of a model-generated test snippet."""
    out = []
    for line in text.splitlines():
        s = line.strip()
        if s.startswith("assert ") and "==" in s:
            out.append(s)
    return out


def run_code(code: str, tests: list) -> str | None:
    """Run code against tests.  Return an error snippet or None if all pass."""
    if not code.strip():
        return "empty solution"
    with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False) as f:
        f.write(code + "\n\n" + "\n".join(tests))
        path = f.name
    try:
        p = subprocess.run(
            [sys.executable, "-I", "-S", "-B", path],
            capture_output=True, text=True, timeout=10,
        )
        if p.returncode == 0:
            return None
        return (p.stderr or p.stdout)[-500:]
    except subprocess.TimeoutExpired:
        return "timeout (test)"
    finally:
        os.unlink(path)


def solve(problem: dict, llm) -> str:
    entry = problem["entry_point"]
    user = (
        PROMPT.replace("{{PROMPT}}", problem["prompt"])
        .replace("{{ENTRY_POINT}}", entry)
        .replace("{{EXAMPLES}}", "\n".join(problem["example_tests"]))
    )
    messages = [{"role": "user", "content": user}]

    # --- Phase 1: solution passing the example tests ---
    code = ""
    for attempt in range(MAX_REPAIR):
        reply = llm(messages)
        code = extract_code(reply)
        err = run_code(code, problem["example_tests"])
        if err is None:
            break
        if attempt == MAX_REPAIR - 1:
            return code
        messages.append({"role": "assistant", "content": reply})
        messages.append({
            "role": "user",
            "content": (
                "Your solution above does not pass the example test(s) for this task. "
                "Here is the error it produced:\n```\n%s\n```\n"
                "Carefully re-read the task and the example test. Find what is wrong "
                "(edge cases, expected return type/format, sign conventions, ordering, "
                "etc.) and write a corrected version. Reply with ONLY the complete "
                "corrected Python code in a single ```python code block." % err
            ),
        })

    # --- Phase 2: generate extra edge-case tests ---
    messages.append({"role": "assistant", "content": "```python\n" + code + "\n```"})
    messages.append({
        "role": "user",
        "content": (
            "Now act as a strict tester. Write 4 additional `assert` statements for "
            "the function `%s` that probe hidden edge cases the example tests do not "
            "cover: negative numbers, zeros, empty/single-element inputs, duplicate "
            "values, boundary values, and the exact expected return type/format/order. "
            "Base each expected value on the true correct behavior of the function "
            "described in the task. Reply with ONLY the assert statements, one per "
            "line, no code blocks, no explanations." % entry
        ),
    })
    gen = llm(messages)
    extra = extract_asserts(gen)
    if not extra:
        return code

    # --- Phase 3: verify against generated tests, repair if needed ---
    combined = list(problem["example_tests"]) + extra
    err = run_code(code, combined)
    if err is None:
        return code
    messages.append({"role": "assistant", "content": gen})
    messages.append({
        "role": "user",
        "content": (
            "A strict tester checked your function against extra edge-case tests and "
            "it failed. The failing test run produced this error:\n```\n%s\n```\n"
            "Write a corrected version of `%s` that passes BOTH the original example "
            "tests and these edge cases. Reply with ONLY the complete corrected "
            "Python code in a single ```python code block." % (err, entry)
        ),
    })
    fixed = extract_code(llm(messages))
    # Adopt the fix only if it passes both the examples and the generated tests.
    if run_code(fixed, combined) is None:
        return fixed
    if run_code(fixed, problem["example_tests"]) is None:
        return fixed
    return code
