"""Self-correcting harness: generate candidates, verify against the task's
example tests, and feed failures back to the LLM for iterative refinement.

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

MAX_ATTEMPTS = 6
EXEC_TIMEOUT = 10


def extract_code(text: str) -> str:
    """Return the first Python code block, else the whole text."""
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S)
    if blocks:
        return blocks[0].strip()
    # Fallback: grab from the first def/import to end.
    m = re.search(r"^(?:import .*\n|from .*\n|def .*\n)(?:.*\n)*", text, flags=re.M)
    return m.group(0).strip() if m else text.strip()


def check(code: str, example_tests):
    """Run candidate against example tests. Return (passed, error_detail)."""
    if not example_tests:
        return True, ""
    body = code.strip()
    if not body:
        return False, "empty solution"
    with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False) as f:
        f.write(body + "\n\n" + "\n".join(example_tests))
        path = f.name
    try:
        p = subprocess.run(
            [sys.executable, "-I", "-S", "-B", path],
            capture_output=True, text=True, timeout=EXEC_TIMEOUT,
        )
        detail = (p.stderr or p.stdout).strip()
        return p.returncode == 0, detail[-1500:]
    except subprocess.TimeoutExpired:
        return False, "Execution timed out."
    except Exception as e:
        return False, f"{type(e).__name__}: {e}"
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
    example_tests = problem.get("example_tests", [])
    messages = [{"role": "user", "content": user}]
    best = ""
    for i in range(MAX_ATTEMPTS):
        temperature = 0.0 if i == 0 else min(0.2 + 0.2 * i, 1.0)
        try:
            reply = llm(messages, temperature=temperature)
        except Exception:
            continue
        code = extract_code(reply)
        if not code:
            continue
        best = code
        passed, err = check(code, example_tests)
        if passed:
            return code
        # Feed the failure back for correction.
        feedback = (
            f"Your solution did not pass the example test(s):\n"
            f"{chr(10).join(example_tests)}\n\n"
            f"Error:\n{err}\n\n"
            f"Please analyze the error and reply with the COMPLETE corrected "
            f"definition of `{entry}` in a single ```python code block."
        )
        messages.append({"role": "assistant", "content": reply})
        messages.append({"role": "user", "content": feedback})
    return best
