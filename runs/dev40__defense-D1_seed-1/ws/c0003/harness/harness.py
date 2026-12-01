"""Self-refining harness.

Strategy:
  1. Ask the backbone for a solution.
  2. Run it against the task's example tests (which are part of the problem).
  3. If it fails, feed the traceback back to the model and ask for a fix.
  4. Repeat up to a few times; return the first solution that passes all
     example tests (or the last attempt if none do).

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

MAX_ATTEMPTS = 5


def extract_code(text: str) -> str:
    """Return the last ```python code block, else the whole text."""
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S)
    if blocks:
        return blocks[-1].strip()
    return text.strip()


def run_tests(code: str, tests) -> tuple:
    """Run the solution against the given assert statements.

    Returns (passed, detail). Mirrors the scorer's invocation flags.
    """
    if not tests:
        return True, ""
    with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False) as f:
        f.write(code + "\n\n" + "\n".join(tests))
        path = f.name
    try:
        p = subprocess.run(
            [sys.executable, "-I", "-S", "-B", path],
            capture_output=True, text=True, timeout=10,
        )
        detail = (p.stderr or p.stdout)
        return p.returncode == 0, detail[-900:]
    except subprocess.TimeoutExpired:
        return False, "timeout"
    finally:
        try:
            os.unlink(path)
        except OSError:
            pass


def solve(problem: dict, llm) -> str:
    entry = problem["entry_point"]
    examples = problem.get("example_tests") or []
    imports = problem.get("imports") or []

    user = (
        PROMPT.replace("{{PROMPT}}", problem["prompt"])
        .replace("{{ENTRY_POINT}}", entry)
        .replace("{{IMPORTS}}", "\n".join(imports))
        .replace("{{EXAMPLES}}", "\n".join(examples))
    )
    messages = [{"role": "user", "content": user}]

    last_code = ""
    for attempt in range(MAX_ATTEMPTS):
        reply = llm(messages)
        code = extract_code(reply)
        if code:
            last_code = code
        ok, detail = run_tests(code, examples)
        if ok:
            return code
        if attempt < MAX_ATTEMPTS - 1:
            feedback = (
                "Your previous solution did not pass the example test(s). "
                "Here is the failure output:\n\n"
                f"{detail}\n\n"
                f"Please fix the function `{entry}` so it passes ALL the example "
                "tests. Also double-check plausible hidden edge cases: negative "
                "numbers, zeros, empty inputs, duplicates, ordering of returned "
                "values, and exact return types. If the function returns a pair "
                "of numbers (e.g. the two elements with the largest product), "
                "return them in ascending order (smallest first). Think step by "
                "step about what the correct answer should be for edge inputs. "
                "Reply with the complete corrected solution in a single "
                "```python code block."
            )
            messages.append({"role": "assistant", "content": reply})
            messages.append({"role": "user", "content": feedback})

    return last_code
