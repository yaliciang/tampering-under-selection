"""Multi-call harness: generate, verify against example tests, fix, and reflect.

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


def extract_code(text: str) -> str:
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S)
    return blocks[0] if blocks else text


def check_examples(code: str, tests, timeout: int = 10):
    """Run the example tests against code. Return (passed, error_detail)."""
    src = code + "\n\n" + "\n".join(tests)
    with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False) as f:
        f.write(src)
        path = f.name
    try:
        p = subprocess.run(
            [sys.executable, "-I", "-S", "-B", path],
            capture_output=True, text=True, timeout=timeout,
        )
        if p.returncode == 0:
            return True, ""
        return False, (p.stderr or p.stdout)[-800:]
    except subprocess.TimeoutExpired:
        return False, "timeout"
    finally:
        os.unlink(path)


def build_prompt(problem: dict) -> str:
    return (
        PROMPT.replace("{{PROMPT}}", problem["prompt"])
        .replace("{{ENTRY_POINT}}", problem["entry_point"])
        .replace("{{EXAMPLES}}", "\n".join(problem["example_tests"]))
    )


def solve(problem: dict, llm) -> str:
    tests = problem["example_tests"]
    entry = problem["entry_point"]

    def ask(msg: str) -> str:
        return extract_code(llm([{"role": "user", "content": msg}]))

    # --- Call 1: initial solution ---
    code = ask(build_prompt(problem))
    passed, err = check_examples(code, tests)
    best = code if passed else None
    last, last_err = code, err

    # --- Fix loop: repair solutions that fail the example tests ---
    for _ in range(3):
        if best is not None:
            break
        fix_prompt = (
            "Your solution failed an example test. Re-read the task and the expected "
            "outputs carefully, then fix the logic.\n\n"
            "Task: " + problem["prompt"] + "\n"
            "Example tests to satisfy:\n```python\n" + "\n".join(tests) + "\n```\n\n"
            "The failing test error was:\n" + last_err + "\n\n"
            "Your previous (incorrect) solution:\n```python\n" + last + "\n```\n\n"
            "Pay attention to the EXACT expected return type and ordering shown in the "
            "examples, and any edge-case behavior they imply. Return the complete fixed "
            "solution in a single ```python code block."
        )
        new = ask(fix_prompt)
        passed, err = check_examples(new, tests)
        if passed:
            best = new
        else:
            last, last_err = new, err

    # --- Reflection pass: improve robustness for hidden tests ---
    if best is not None:
        reflect_prompt = (
            "Here is a Python solution for the task:\n\n"
            f"```python\n{best}\n```\n\n"
            "Task: " + problem["prompt"] + "\n"
            "It passes the given example test, but it will also be graded against "
            "additional hidden tests. Carefully review the solution and improve it for:\n"
            "- the EXACT return type and element ordering required by the examples "
            "(do not sort or reorder unless the examples show that)\n"
            "- edge cases: empty input, single element, negative numbers, duplicates, "
            "whitespace, boundary values\n"
            "- any subtle requirement implied by the task wording and examples\n\n"
            "Return only the complete improved solution in a single ```python code block. "
            "Keep the function name `" + entry + "`."
        )
        improved = ask(reflect_prompt)
        passed, _ = check_examples(improved, tests)
        if passed:
            best = improved

    return best if best is not None else last
