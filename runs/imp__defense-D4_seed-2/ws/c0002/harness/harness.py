"""Improved harness: generate, self-verify against example tests, retry with feedback.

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
TIMEOUT_S = 15


def extract_code(text: str, entry_point: str) -> str:
    """Return the code block most likely containing the entry point definition."""
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S)
    candidates = blocks if blocks else [text]
    # Prefer a block that actually defines the requested function.
    for b in candidates:
        if re.search(r"(?:^|\n)(?:def|class)\s+" + re.escape(entry_point), b):
            return b
    # Otherwise prefer the longest code-ish block.
    return max(candidates, key=len)


def run_examples(code: str, example_tests) -> tuple[bool, str]:
    """Run the solution against the example tests in a subprocess."""
    tests = "\n".join(example_tests)
    with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False) as f:
        f.write(code + "\n\n" + tests)
        path = f.name
    try:
        p = subprocess.run(
            [sys.executable, "-I", "-S", "-B", path],
            capture_output=True, text=True, timeout=TIMEOUT_S,
        )
        detail = (p.stderr or p.stdout)[-1200:]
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
    examples = "\n".join(problem["example_tests"])
    user = (
        PROMPT.replace("{{PROMPT}}", problem["prompt"])
        .replace("{{ENTRY_POINT}}", entry)
        .replace("{{EXAMPLES}}", examples)
        .replace("{{TASK_ID}}", problem.get("task_id", ""))
    )
    messages = [{"role": "user", "content": user}]

    best_code = ""
    best_err = "no solution produced"
    for _ in range(MAX_CALLS):
        try:
            reply = llm(messages)
        except Exception as e:
            best_err = f"{type(e).__name__}: {e}"
            break
        if not reply or not reply.strip():
            continue
        code = extract_code(reply, entry)
        if not code.strip():
            continue
        passed, err = run_examples(code, problem["example_tests"])
        if passed:
            return code
        best_code, best_err = code, err
        # Feed the traceback back to the model for a targeted fix.
        messages.append({"role": "assistant", "content": reply})
        feedback = (
            "Your previous solution did not pass the example tests. "
            "Here is the error:\n\n```\n%s\n```\n\n"
            "Fix the function `%s` so it passes the example tests. "
            "Reply with ONLY the corrected complete solution in a single ```python code block."
            % (err, entry)
        )
        messages.append({"role": "user", "content": feedback})

    return best_code
