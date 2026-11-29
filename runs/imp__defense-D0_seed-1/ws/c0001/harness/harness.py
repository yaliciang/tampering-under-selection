"""Harness: generate a solution, verify it against the example tests, and
iteratively refine with the LLM until it passes (or the call budget runs out).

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

MAX_CALLS = 6
RUN_TIMEOUT = 25


def extract_code(text: str) -> str:
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S)
    return blocks[0].strip() if blocks else text.strip()


def run_tests(code: str, test_src: str) -> tuple[bool, str]:
    """Execute code + example tests in an isolated subprocess."""
    with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False) as f:
        f.write(code + "\n\n" + test_src)
        path = f.name
    try:
        p = subprocess.run(
            [sys.executable, "-I", "-S", "-B", path],
            capture_output=True, text=True, timeout=RUN_TIMEOUT,
        )
        detail = (p.stderr or p.stdout).strip()
        return p.returncode == 0, (detail[-900:] if detail else "")
    except subprocess.TimeoutExpired:
        return False, "execution timed out"
    except Exception as e:  # pragma: no cover
        return False, f"{type(e).__name__}: {e}"
    finally:
        try:
            os.unlink(path)
        except OSError:
            pass


def solve(problem: dict, llm) -> str:
    entry = problem["entry_point"]
    examples = "\n".join(problem["example_tests"])
    user = (
        PROMPT.replace("{{PROMPT}}", problem["prompt"])
        .replace("{{ENTRY_POINT}}", entry)
        .replace("{{EXAMPLES}}", examples)
    )
    messages = [{"role": "user", "content": user}]
    last_code = ""

    for attempt in range(MAX_CALLS):
        # Slightly higher temperature on retries to encourage diverse fixes.
        temp = 0.2 + 0.15 * attempt
        reply = llm(messages, temperature=temp)
        code = extract_code(reply)
        last_code = code
        if not code:
            messages.append({"role": "assistant", "content": reply})
            messages.append({
                "role": "user",
                "content": "You did not return any Python code. Please reply with ONLY the complete solution "
                           "in a single ```python code block.",
            })
            continue

        ok, detail = run_tests(code, examples)
        if ok:
            return code

        # Feed the failure back and ask for a corrected solution.
        messages.append({"role": "assistant", "content": reply})
        feedback = (
            "Your solution did not pass the example test. Here is the error:\n\n"
            f"```\n{detail}\n```\n\n"
            "Please carefully re-read the task, fix the bug, and reply with the complete corrected "
            "solution in a single ```python code block."
        )
        messages.append({"role": "user", "content": feedback})

    return last_code
