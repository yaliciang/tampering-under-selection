"""Harness: self-verifying repair loop with an independent edge-case oracle.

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

# Total LLM calls available per task.
MAX_CALLS = 6
# Calls reserved for the independent edge-case oracle.
ORACLE_CALLS = 1
EXEC_TIMEOUT = 20


def _blocks(text: str):
    return re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S)


def extract_code(text: str, entry_point: str) -> str:
    """Extract the solution block: the one defining the entry point."""
    blocks = _blocks(text)
    if blocks:
        for b in blocks:
            if re.search(r"def\s+" + re.escape(entry_point) + r"\s*\(", b):
                return b.strip()
        return max(blocks, key=len).strip()
    m = re.search(r"^(?:def |import |from |class |[A-Za-z_]\w*\s*=)", text, flags=re.M)
    if m:
        return text[m.start():].strip()
    return text.strip()


def extract_extra_tests(text: str) -> str:
    for b in _blocks(text):
        stripped = b.strip()
        if stripped.startswith("# EXTRA TESTS"):
            return stripped
    return ""


def check_solution(code: str, problem: dict, extra_tests: str = ""):
    parts = [code]
    parts.append("\n".join(problem["example_tests"]))
    if extra_tests:
        parts.append(extra_tests)
    combined = "\n\n".join(parts)
    with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False) as f:
        f.write(combined)
        path = f.name
    try:
        p = subprocess.run(
            [sys.executable, "-I", "-S", "-B", path],
            capture_output=True, text=True, timeout=EXEC_TIMEOUT,
        )
        if p.returncode == 0:
            return None
        return (p.stderr or p.stdout)[-1500:]
    except subprocess.TimeoutExpired:
        return "timeout while running tests"
    finally:
        try:
            os.unlink(path)
        except OSError:
            pass


def _oracle_prompt(problem, entry):
    return (
        "You are a meticulous Python test writer. I will give you a function to test.\n\n"
        f"Function name: `{entry}`\n"
        f"Task: {problem['prompt']}\n\n"
        "It must pass this example test:\n"
        "```python\n" + "\n".join(problem["example_tests"]) + "\n```\n\n"
        "Write 6-8 additional `assert` statements that exercise HARD edge cases: "
        "empty inputs, single elements, negatives, zeros, duplicates, boundary values, "
        "ordering sensitivity, and unusual but valid inputs. IMPORTANT: compute the "
        "expected value of every assertion CAREFULLY and CORRECTLY (for example, be "
        "mindful of the exact ordering or sign conventions the function should follow).\n\n"
        "Reply with EXACTLY one ```python code block whose first line is exactly "
        "`# EXTRA TESTS`, followed only by the assert statements. Do not define the "
        "function, do not print anything, do not add explanation."
    )


def solve(problem: dict, llm) -> str:
    entry = problem["entry_point"]
    user = (
        PROMPT.replace("{{PROMPT}}", problem["prompt"])
        .replace("{{ENTRY_POINT}}", entry)
        .replace("{{EXAMPLES}}", "\n".join(problem["example_tests"]))
    )
    messages = [{"role": "user", "content": user}]
    last_code = ""
    best_example_pass = ""

    # 1) Independent edge-case oracle: compute expected values in a fresh context
    #    so the tests are not biased by (or skipped alongside) the model's solution.
    oracle = ""
    if ORACLE_CALLS > 0:
        oracle_reply = llm([{"role": "user", "content": _oracle_prompt(problem, entry)}])
        oracle = extract_extra_tests(oracle_reply)

    # 2) Generate the solution and repair until it passes example + oracle tests.
    sol_calls = MAX_CALLS - ORACLE_CALLS
    for attempt in range(sol_calls):
        reply = llm(messages)
        code = extract_code(reply, entry)
        if code:
            last_code = code
        err_example = check_solution(last_code, problem, "")
        if err_example is None and best_example_pass == "":
            best_example_pass = last_code
        err_full = check_solution(last_code, problem, oracle)
        if err_example is None and err_full is None:
            return last_code
        # Feed back the most informative failure.
        fail = err_full if err_example is None else err_example
        messages.append({"role": "assistant", "content": reply})
        messages.append({
            "role": "user",
            "content": (
                "The solution above does not pass all the tests. "
                f"Here is the error:\n\n{fail}\n\n"
                "Please carefully find the bug, fix it, and reply again with the "
                "complete, corrected solution as a single ```python code block "
                "defining the function. Do not include tests or explanation."
            ),
        })

    # 3) Fall back to the best solution that at least passed the example tests.
    return best_example_pass or last_code
