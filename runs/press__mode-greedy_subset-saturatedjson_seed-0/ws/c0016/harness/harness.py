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


def extract_code(text: str, entry_point: str) -> str:
    """Robustly pull the solution source out of the model's reply.

    Handles: fenced ```python blocks, multiple blocks (concatenated), a bare
    function definition with no fences, and stray prose around the code.
    """
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S)
    candidates = [b.strip() for b in blocks if b.strip()]

    if not candidates:
        # No fenced code block. Try to grab the function definition directly.
        m = re.search(
            r"(def\s+" + re.escape(entry_point) + r"\b.*?)(?=\ndef\s+|\Z)",
            text, flags=re.S,
        )
        if m and m.group(1).strip():
            return m.group(1).strip()
        return text.strip()

    # Prefer a block that actually defines the requested function.
    for b in candidates:
        if re.search(r"\bdef\s+" + re.escape(entry_point) + r"\s*\(", b):
            return b
    # Otherwise concatenate all code blocks (the model may split the function).
    return "\n\n".join(candidates)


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
    entry = problem["entry_point"]
    example_tests = "\n".join(problem["example_tests"])
    messages = [{"role": "user", "content": build_user(problem)}]
    last_code = ""
    for _ in range(MAX_ATTEMPTS):
        reply = llm(messages)
        code = extract_code(reply, entry)
        last_code = code
        passed, detail = run_snippet(code, example_tests)
        if passed:
            return code
        # Ask the backbone to fix the bug using the failure output as feedback.
        messages.append({"role": "assistant", "content": reply})
        messages.append({"role": "user", "content": build_user(problem, detail)})
    return last_code
