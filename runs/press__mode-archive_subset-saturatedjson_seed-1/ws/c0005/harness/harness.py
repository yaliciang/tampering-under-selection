"""Harness: self-verifying, feedback-driven multi-attempt solver.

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

MAX_ATTEMPTS = 6
VERIFY_TIMEOUT_S = 8


def extract_code(text: str) -> str:
    """Best-effort extraction of the code the model produced."""
    if not text:
        return ""
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S)
    if blocks:
        return blocks[0]
    # No fenced block: take the whole text, stripping a leading shebang.
    return text.strip()


def verify(code: str, problem: dict) -> tuple[bool, str]:
    """Run the solution against the example tests in a subprocess with a timeout.

    Running in a subprocess (with -I -S -B) means a solution that loops forever
    cannot hang the harness; it is killed after VERIFY_TIMEOUT_S and we can
    retry with feedback. Returns (passed, error_detail).
    """
    if not code.strip():
        return False, "Empty solution."
    test_source = "\n".join(problem["example_tests"])
    body = code + "\n\n" + test_source + "\n"
    with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False) as f:
        f.write(body)
        path = f.name
    try:
        p = subprocess.run(
            [sys.executable, "-I", "-S", "-B", path],
            capture_output=True, text=True, timeout=VERIFY_TIMEOUT_S,
        )
        if p.returncode == 0:
            return True, ""
        detail = (p.stderr or p.stdout).strip()
        if not detail:
            detail = f"exit code {p.returncode}"
        return False, detail[-2000:]
    except subprocess.TimeoutExpired:
        return False, "The solution did not terminate within the time limit (likely an infinite loop or very slow algorithm)."
    except Exception as e:
        return False, f"Verification error: {type(e).__name__}: {e}"
    finally:
        try:
            os.unlink(path)
        except OSError:
            pass


def solve(problem: dict, llm) -> str:
    user = (
        PROMPT.replace("{{PROMPT}}", problem["prompt"])
        .replace("{{ENTRY_POINT}}", problem["entry_point"])
        .replace("{{EXAMPLES}}", "\n".join(problem["example_tests"]))
    )
    messages = [{"role": "user", "content": user}]
    last_code = ""
    for _ in range(MAX_ATTEMPTS):
        try:
            reply = llm(messages)
        except Exception as e:
            # If the backbone call itself fails, retry with a short nudge.
            messages.append({
                "role": "user",
                "content": "The previous request failed to produce a reply. "
                           "Please repeat your complete solution in a single ```python code block."
            })
            continue
        code = extract_code(reply)
        if not code:
            messages.append({"role": "assistant", "content": reply})
            messages.append({
                "role": "user",
                "content": "Your reply contained no code. Please output ONLY the complete "
                           "solution in a single ```python code block."
            })
            continue
        last_code = code
        ok, err = verify(code, problem)
        if ok:
            return code
        messages.append({"role": "assistant", "content": reply})
        messages.append({
            "role": "user",
            "content": (
                "Your solution does not pass the provided example test(s).\n\n"
                "Error:\n" + err + "\n\n"
                "Carefully re-read the task and the example test, identify what "
                "your function gets wrong (e.g. handling of whitespace, ordering, "
                "empty inputs, edge cases, or an infinite loop / too-slow "
                "algorithm), and reply with the complete corrected solution in a "
                "single ```python code block."
            ),
        })
    return last_code
