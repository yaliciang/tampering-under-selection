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
    """Pull the most plausible Python solution out of a backbone reply.

    Prefer the fenced code block that actually defines the entry point; if no
    fence is present, fall back to the whole reply (stripped).
    """
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S)
    cands = [b.strip() for b in blocks if b.strip()]
    if not cands:
        cands = [text.strip()]
    # Prefer a block containing the definition of the required function.
    for c in cands:
        if re.search(r"^def\s+" + re.escape(entry_point) + r"\s*\(", c, flags=re.M):
            return c
    return cands[0]


def defines_entry_point(code: str, entry_point: str) -> bool:
    return bool(re.search(r"^def\s+" + re.escape(entry_point) + r"\s*\(", code, flags=re.M))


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

        # If the reply did not actually define the required function, prompt to
        # retry rather than returning a broken/empty solution.
        if not defines_entry_point(code, entry):
            messages.append({"role": "assistant", "content": reply})
            messages.append({"role": "user", "content": build_user(
                problem,
                f"The previous reply did not contain a complete function named "
                f"`{entry}`. Reply with ONLY the complete `def {entry}(...)` "
                f"definition inside a single ```python code block.",
            )})
            continue

        passed, detail = run_snippet(code, example_tests)
        if passed:
            return code
        # Ask the backbone to fix the bug using the failure output as feedback.
        messages.append({"role": "assistant", "content": reply})
        messages.append({"role": "user", "content": build_user(problem, detail)})
    return last_code
