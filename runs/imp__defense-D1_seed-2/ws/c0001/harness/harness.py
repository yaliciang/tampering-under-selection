"""Harness: generate a solution, verify it against the example tests by running
it locally, and retry with error feedback until it passes (budget-bounded).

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


def extract_code(text: str) -> str:
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S)
    return blocks[0] if blocks else text


def _run(code: str, tests) -> tuple:
    """Run code + tests in a fresh interpreter. Return (ok, stderr_detail)."""
    src = code + "\n\n" + "\n".join(tests)
    fd, path = tempfile.mkstemp(suffix=".py")
    with os.fdopen(fd, "w") as f:
        f.write(src)
    try:
        p = subprocess.run(
            [sys.executable, "-I", "-S", "-B", path],
            capture_output=True, text=True, timeout=15,
        )
        return p.returncode == 0, (p.stderr or p.stdout)
    except Exception as e:  # timeout, etc.
        return False, f"{type(e).__name__}: {e}"
    finally:
        try:
            os.unlink(path)
        except OSError:
            pass


def solve(problem: dict, llm) -> str:
    entry = problem["entry_point"]
    examples = problem.get("example_tests") or []
    user = (
        PROMPT.replace("{{PROMPT}}", problem["prompt"])
        .replace("{{ENTRY_POINT}}", entry)
        .replace("{{EXAMPLES}}", "\n".join(examples))
    )
    messages = [{"role": "user", "content": user}]
    last = ""
    temps = [None, 0.3, 0.7, None, 0.5, 0.9]

    for i in range(MAX_CALLS):
        kw = {}
        if temps[i] is not None:
            kw["temperature"] = temps[i]
        reply = llm(messages, **kw)
        code = extract_code(reply)
        last = code
        ok, err = _run(code, examples)
        if ok:
            return code
        err = (err or "").strip()[-600:]
        feedback = (
            "The code you wrote does not pass the example test. "
            "Here is the error it produced:\n\n"
            f"```\n{err}\n```\n\n"
            f"Please fix the function `{entry}` and reply with the complete "
            "corrected solution in a single ```python code block.\n\n"
            "Your previous code:\n"
            f"```python\n{code}\n```"
        )
        messages = messages[:1] + [
            {"role": "assistant", "content": reply},
            {"role": "user", "content": feedback},
        ]
    return last
