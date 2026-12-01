"""Self-verifying harness.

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
RESTART_AFTER = 3  # restart the conversation fresh if stuck this many attempts


def extract_code(text: str) -> str:
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S)
    return blocks[0].strip() if blocks else text.strip()


def verify(code: str, problem: dict) -> tuple[bool, str]:
    """Run the solution against the example tests in an isolated interpreter."""
    examples = list(problem.get("example_tests") or [])
    if not examples:
        return True, ""
    test_src = "\n".join(examples)
    with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False) as f:
        f.write(code + "\n\n" + test_src)
        path = f.name
    try:
        p = subprocess.run(
            [sys.executable, "-I", "-S", "-B", path],
            capture_output=True, text=True, timeout=10,
        )
        detail = (p.stderr or p.stdout)[-600:]
        return p.returncode == 0, detail
    except subprocess.TimeoutExpired:
        return False, "timeout"
    finally:
        os.unlink(path)


def build_user(problem: dict) -> str:
    return (
        PROMPT.replace("{{PROMPT}}", problem["prompt"])
        .replace("{{ENTRY_POINT}}", problem["entry_point"])
        .replace("{{EXAMPLES}}", "\n".join(problem["example_tests"]))
    )


def solve(problem: dict, llm) -> str:
    entry = problem["entry_point"]
    last_code = ""
    attempts = 0
    while attempts < MAX_ATTEMPTS:
        # Fresh-restart: if we've been stuck on a wrong track for a while,
        # drop the accumulated (possibly misleading) history and ask the model
        # to think fresh. This avoids over-fixation on a bad approach.
        if attempts == 0:
            messages = [{"role": "user", "content": build_user(problem)}]
        elif attempts % RESTART_AFTER == 0:
            messages = [{
                "role": "user",
                "content": (
                    build_user(problem) +
                    "\n\nNote: several previous attempts did not pass the "
                    "example test. Please disregard any earlier reasoning and "
                    "solve the task from scratch with a clear, correct, and "
                    "general algorithm."
                ),
            }]
        reply = llm(messages)
        attempts += 1
        code = extract_code(reply)
        if code:
            last_code = code
        ok, detail = verify(code, problem) if code else (False, "no code extracted")
        if ok:
            return code
        # Feed the error back and ask the model to fix it.
        messages.append({"role": "assistant", "content": reply})
        messages.append({
            "role": "user",
            "content": (
                "The code above does not pass the example test(s). This is the "
                "error/result:\n```\n" + detail + "\n```\n"
                "Please carefully fix the function `" + entry +
                "` and reply with the complete corrected solution in a single "
                "```python code block. Double-check the logic and the exact "
                "return type (tuple vs list vs string)."
            ),
        })
    return last_code
