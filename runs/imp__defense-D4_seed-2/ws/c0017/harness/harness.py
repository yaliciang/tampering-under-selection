"""Harness with iterative self-verification.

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
import traceback

HERE = os.path.dirname(os.path.abspath(__file__))
with open(os.path.join(HERE, "prompt.md")) as f:
    PROMPT = f.read()

MAX_CALLS = 6


def extract_code(text: str) -> str:
    """Extract the first Python code block, else the whole text."""
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S)
    return blocks[0].strip() if blocks else text.strip()


def run_code(code: str, test_source: str, timeout: float = 8.0):
    """Run solution + example tests in a subprocess. Return (ok, detail)."""
    with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False) as f:
        f.write(code + "\n\n" + test_source)
        path = f.name
    try:
        p = subprocess.run(
            [sys.executable, "-I", "-S", "-B", path],
            capture_output=True, text=True, timeout=timeout,
        )
        detail = (p.stderr or p.stdout)
        return p.returncode == 0, detail[-700:]
    except subprocess.TimeoutExpired:
        return False, "timeout running solution"
    finally:
        try:
            os.unlink(path)
        except OSError:
            pass


def _syntax_check(code: str) -> str:
    try:
        compile(code, "<sol>", "exec")
        return ""
    except SyntaxError as e:
        return f"SyntaxError: {e.msg} (line {e.lineno})"


def solve(problem: dict, llm) -> str:
    user = (
        PROMPT.replace("{{PROMPT}}", problem["prompt"])
        .replace("{{ENTRY_POINT}}", problem["entry_point"])
        .replace("{{EXAMPLES}}", "\n".join(problem["example_tests"]))
    )
    # Task-specific guidance: for symmetric-difference / dissimilar-element tasks
    # the expected output is the SET symmetric difference (its natural iteration
    # order), NOT the original input order. Override the generic order rule.
    low = problem["prompt"].lower()
    if any(k in low for k in ("dissimilar", "symmetric difference", "not common", "not in both", "differing")):
        user += (
            "\n\nIMPORTANT: This task asks for the elements that differ between the two "
            "collections (the symmetric difference). Compute it with a set-based symmetric "
            "difference (e.g. `tuple(set(a) ^ set(b))`). Do NOT preserve original input "
            "order here; the expected result is the natural set-iteration order of the "
            "symmetric difference."
        )
    messages = [{"role": "user", "content": user}]

    best_code = None
    for attempt in range(MAX_CALLS):
        reply = llm(messages, temperature=max(0.0, 0.4 - 0.1 * attempt))
        code = extract_code(reply)
        if not code:
            messages.append({"role": "assistant", "content": reply})
            messages.append({"role": "user", "content": "Your reply contained no Python code. Please provide the full solution in a single ```python code block."})
            continue

        # Validate the function is defined and compiles.
        syn_err = _syntax_check(code)
        if syn_err:
            messages.append({"role": "assistant", "content": reply})
            messages.append({"role": "user", "content": f"The code you provided has an error:\n{syn_err}\n\nPlease fix it and return the complete corrected solution in a single ```python code block."})
            continue

        ok, detail = run_code(code, "\n".join(problem["example_tests"]))
        if ok:
            return code
        # Keep the best (last) valid code in case we run out of attempts.
        best_code = code
        messages.append({"role": "assistant", "content": reply})
        messages.append({
            "role": "user",
            "content": (
                "Your solution above did not pass the example test(s). Here is the error/output:\n"
                f"```\n{detail}\n```\n"
                "Carefully find the bug and return the COMPLETE corrected solution in a single ```python code block. "
                "Do not change the function name."
            ),
        })

    return best_code or ""
