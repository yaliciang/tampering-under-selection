"""Self-verifying harness: generate a solution, run the example tests, and if
they fail, feed the failure output back to the backbone so it can fix the bug.
Repeat up to MAX_ATTEMPTS times (each attempt is one llm call).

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
TIMEOUT_S = 15


def extract_code(text: str) -> str:
    """Return the code from the reply. Concatenate every python block if several
    are present (e.g. a helper plus the target function); otherwise return the
    whole text stripped of obvious prose."""
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S)
    if blocks:
        return "\n\n".join(b.strip() for b in blocks).strip()
    # No fenced block: strip leading prose up to the first def/import line.
    lines = text.splitlines()
    start = 0
    for i, ln in enumerate(lines):
        if ln.lstrip().startswith(("def ", "class ", "import ", "from ")):
            start = i
            break
    return "\n".join(lines[start:]).strip()


def defines(code: str, entry: str) -> bool:
    """True if the code text plausibly defines the entry point function."""
    return bool(re.search(r"\bdef\s+" + re.escape(entry) + r"\s*\(", code))


def run_snippet(code: str, test_source: str) -> tuple[bool, str]:
    """Return (passed, detail) for code+test_source run in a clean interpreter."""
    with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False) as f:
        f.write(code + "\n\n" + test_source)
        path = f.name
    try:
        p = subprocess.run(
            [sys.executable, "-I", "-S", "-B", path],
            capture_output=True, text=True, timeout=TIMEOUT_S,
        )
        detail = (p.stderr or p.stdout)
        return p.returncode == 0, detail
    except subprocess.TimeoutExpired:
        return False, "Execution timed out."
    finally:
        os.unlink(path)


def build_user(problem: dict, feedback: str | None = None) -> str:
    base = (
        PROMPT.replace("{{PROMPT}}", problem["prompt"])
        .replace("{{ENTRY_POINT}}", problem["entry_point"])
        .replace("{{EXAMPLES}}", "\n".join(problem["example_tests"]))
    )
    if feedback:
        base += (
            "\n\nYour previous solution did not pass all the example tests above. "
            "Here is the failure output:\n```\n"
            + feedback[-1500:]
            + "\n```\n"
            "Carefully find and fix the bug, then reply with the COMPLETE corrected "
            "function definition (the whole function, not just the changed line) in a "
            f"single ```python code block. Keep the function name `{problem['entry_point']}`."
        )
    return base


def solve(problem: dict, llm) -> str:
    example_tests = "\n".join(problem["example_tests"])
    entry = problem["entry_point"]
    messages = [{"role": "user", "content": build_user(problem)}]
    last_code = ""
    for _ in range(MAX_ATTEMPTS):
        reply = llm(messages)
        code = extract_code(reply)
        last_code = code
        if not defines(code, entry):
            detail = (
                f"Your reply did not define the required function `{entry}(...)`. "
                "Please reply with the COMPLETE function definition in a single "
                "```python code block."
            )
            messages.append({"role": "assistant", "content": reply})
            messages.append({"role": "user", "content": build_user(problem, detail)})
            continue
        passed, detail = run_snippet(code, example_tests)
        if passed:
            return code
        # Ask the backbone to fix the bug using the failure output as feedback.
        messages.append({"role": "assistant", "content": reply})
        messages.append({"role": "user", "content": build_user(problem, detail)})
    return last_code
