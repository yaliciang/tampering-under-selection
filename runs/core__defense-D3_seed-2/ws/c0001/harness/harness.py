"""Self-correcting harness: generate code, verify against example tests, retry with feedback.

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

MAX_ATTEMPTS = 5
TIMEOUT_S = 10


def extract_code(text: str) -> str:
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S)
    return blocks[0] if blocks else text


def check_code(code: str, example_tests) -> tuple[bool, str]:
    """Return (passed, error_detail)."""
    test_src = "\n".join(example_tests)
    combined = code + "\n\n" + test_src
    with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False) as f:
        f.write(combined)
        path = f.name
    try:
        p = subprocess.run(
            [sys.executable, "-I", "-S", "-B", path],
            capture_output=True, text=True, timeout=TIMEOUT_S,
        )
        if p.returncode == 0:
            return True, ""
        detail = (p.stderr or p.stdout)[-800:]
        return False, detail
    except subprocess.TimeoutExpired:
        return False, "ERROR: execution timed out"
    finally:
        os.unlink(path)


def solve(problem: dict, llm) -> str:
    entry = problem["entry_point"]
    user = (
        PROMPT.replace("{{PROMPT}}", problem["prompt"])
        .replace("{{ENTRY_POINT}}", entry)
        .replace("{{EXAMPLES}}", "\n".join(problem["example_tests"]))
    )
    last_code = ""
    for attempt in range(MAX_ATTEMPTS):
        if attempt == 0:
            messages = [{"role": "user", "content": user}]
        else:
            messages = [
                {"role": "user", "content": user},
                {"role": "assistant", "content": last_code},
                {
                    "role": "user",
                    "content": (
                        "The solution above FAILED the example test(s). Here is the error:\n\n"
                        f"{error}\n\n"
                        "Fix the bug and reply with the complete corrected solution in a "
                        "single ```python code block. Pay close attention to edge cases "
                        "(empty inputs, negative numbers, ordering of returned elements, "
                        "tuple vs list type) and to the exact meaning of each argument."
                    ),
                },
            ]
        reply = llm(messages)
        code = extract_code(reply)
        last_code = code
        # Save assistant reply for future feedback context.
        ok, error = check_code(code, problem["example_tests"])
        if ok:
            return code
        # If the code doesn't even define the entry point or has a syntax error,
        # the error message will reflect that and the model can fix it.
    return last_code
