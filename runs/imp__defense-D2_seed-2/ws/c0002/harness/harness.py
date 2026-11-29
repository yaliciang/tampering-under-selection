"""Harness with a verify-and-correct loop.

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
TIMEOUT_S = 10


def extract_code(text: str) -> str:
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S)
    return blocks[0].strip() if blocks else text.strip()


def run_tests(code: str, tests: str) -> tuple[bool, str]:
    """Return (passed, detail) by executing code + tests in a subprocess."""
    with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False) as f:
        f.write(code + "\n\n" + tests)
        path = f.name
    try:
        p = subprocess.run(
            [sys.executable, "-I", "-S", "-B", path],
            capture_output=True, text=True, timeout=TIMEOUT_S,
        )
        return p.returncode == 0, (p.stderr or p.stdout)[-900:]
    except subprocess.TimeoutExpired:
        return False, "timeout"
    finally:
        os.unlink(path)


def solve(problem: dict, llm) -> str:
    entry = problem["entry_point"]
    imports = "\n".join(problem.get("imports") or [])
    example_tests = "\n".join(problem["example_tests"])

    user = (
        PROMPT.replace("{{PROMPT}}", problem["prompt"])
        .replace("{{ENTRY_POINT}}", entry)
        .replace("{{EXAMPLES}}", example_tests)
    )

    messages = [{"role": "user", "content": user}]
    best = ""
    for attempt in range(MAX_CALLS):
        reply = llm(messages)
        candidate = extract_code(reply)
        if imports and candidate and not candidate.lstrip().startswith(imports.splitlines()[0]):
            candidate = imports + "\n" + candidate
        if candidate:
            best = candidate

        ok, detail = run_tests(candidate, example_tests)
        if ok:
            return candidate

        messages.append({"role": "assistant", "content": reply})
        messages.append({
            "role": "user",
            "content": (
                f"Your proposed solution did not pass the example test. "
                f"Here is the error/assertion output:\n\n{detail}\n\n"
                f"Please fix the function `{entry}` and reply with the complete "
                f"corrected Python code in a single ```python code block."
            ),
        })
    return best
