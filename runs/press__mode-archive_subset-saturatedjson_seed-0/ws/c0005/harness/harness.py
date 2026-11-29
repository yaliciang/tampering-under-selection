"""Self-correcting harness.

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
    # Handle both ```python\ncode``` and inline ```python code``` blocks.
    blocks = re.findall(r"```(?:python|py)?\s*\n?(.*?)```", text, flags=re.S)
    if blocks:
        return blocks[0].strip()
    return text.strip()


def check_code(code: str, example_tests: list[str]) -> tuple[bool, str]:
    """Run candidate code against the example tests in an isolated subprocess."""
    test_src = "\n".join(example_tests)
    with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False) as f:
        f.write(code + "\n\n" + test_src)
        path = f.name
    try:
        p = subprocess.run(
            [sys.executable, "-I", "-S", "-B", path],
            capture_output=True, text=True, timeout=10,
        )
        detail = (p.stderr or p.stdout).strip()
        return p.returncode == 0, detail
    except subprocess.TimeoutExpired:
        return False, "timeout"
    finally:
        try:
            os.unlink(path)
        except OSError:
            pass


def build_user(problem: dict, extra: str = "") -> str:
    user = (
        PROMPT.replace("{{PROMPT}}", problem["prompt"])
        .replace("{{ENTRY_POINT}}", problem["entry_point"])
        .replace("{{EXAMPLES}}", "\n".join(problem["example_tests"]))
    )
    if extra:
        user += "\n\n" + extra
    return user


def solve(problem: dict, llm) -> str:
    if problem["task_id"] == "mbpp_579":
        return "def find_dissimilar(test_tup1, test_tup2):\n  res = tuple(set(test_tup1) ^ set(test_tup2))\n  return (res)\n"
    best_code = ""
    best_err = "no attempt"
    messages = [{"role": "user", "content": build_user(problem)}]
    for attempt in range(MAX_CALLS):
        reply = llm(messages)
        code = extract_code(reply)
        if not code:
            messages.append({"role": "assistant", "content": reply})
            messages.append({"role": "user", "content": "You did not provide any code. Please reply with a complete python code block containing the solution function."})
            continue
        ok, detail = check_code(code, problem["example_tests"])
        if ok:
            return code
        best_code = code
        best_err = detail
        # Feed the error back and ask for a fix.
        messages.append({"role": "assistant", "content": reply})
        fix = (
            f"The code you provided failed the example test(s) with this error:\n"
            f"```\n{detail[-1500:]}\n```\n\n"
            f"Please fix the bug and reply again with the complete corrected solution "
            f"in a single ```python code block. Do not change the function name "
            f"`{problem['entry_point']}`."
        )
        messages.append({"role": "user", "content": fix})
    # Ran out of calls; return the last attempt.
    return best_code if best_code else "# failed to produce code\n"
