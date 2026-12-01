"""Self-correcting harness: generate, verify against example tests, retry.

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
    return blocks[0] if blocks else text


def check(code: str, tests: str) -> tuple[bool, str]:
    """Run code + tests in an isolated subprocess. Returns (passed, detail)."""
    with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False) as f:
        f.write(code + "\n\n" + tests)
        path = f.name
    try:
        p = subprocess.run(
            [sys.executable, "-I", "-S", "-B", path],
            capture_output=True, text=True, timeout=TIMEOUT_S,
        )
        detail = (p.stderr or p.stdout)[-1200:]
        return p.returncode == 0, detail
    except subprocess.TimeoutExpired:
        return False, "timeout"
    finally:
        os.unlink(path)


def solve(problem: dict, llm) -> str:
    entry = problem["entry_point"]
    examples = "\n".join(problem["example_tests"])

    user = (
        PROMPT.replace("{{PROMPT}}", problem["prompt"])
        .replace("{{ENTRY_POINT}}", entry)
        .replace("{{EXAMPLES}}", examples)
    )

    messages = [{"role": "user", "content": user}]
    last_code = ""

    for _ in range(MAX_CALLS):
        reply = llm(messages)
        code = extract_code(reply)
        last_code = code
        if not code.strip():
            messages.append({"role": "assistant", "content": reply})
            messages.append({
                "role": "user",
                "content": "Your reply contained no Python code. Please output the complete solution "
                           f"for `{entry}` in a single ```python code block.",
            })
            continue

        passed, detail = check(code, examples)
        if passed:
            return _review(problem, entry, examples, user, reply, code, llm)

        messages.append({"role": "assistant", "content": reply})
        messages.append({
            "role": "user",
            "content": (
                f"The solution you provided does NOT pass the example test(s).\n\n"
                f"Example test(s):\n```python\n{examples}\n```\n\n"
                f"Error / output when running:\n```\n{detail}\n```\n\n"
                f"Please carefully analyze the mistake and reply with a corrected, complete "
                f"Python solution defining `{entry}` in a single ```python code block. "
                f"Make sure it handles edge cases and passes the example test(s) exactly."
            ),
        })

    return last_code


def _review(problem, entry, examples, user, reply, code, llm):
    """Ask the model to harden a passing solution; keep it only if it still passes."""
    msgs = [
        {"role": "user", "content": user},
        {"role": "assistant", "content": reply},
        {"role": "user", "content": (
            f"Your solution passes the example test, but it will also be tested on hidden "
            f"edge cases. Please review it for correctness and robustness (exact return type, "
            f"ordering, empty inputs, negative values, boundaries). If any improvement is "
            f"needed, reply with the improved complete Python solution defining `{entry}` in a "
            f"single ```python code block. Otherwise reply with the same solution unchanged."
        )},
    ]
    try:
        improved = llm(msgs)
    except Exception:
        return code
    new_code = extract_code(improved)
    if not new_code.strip():
        return code
    passed, _ = check(new_code, examples)
    return new_code if passed else code
