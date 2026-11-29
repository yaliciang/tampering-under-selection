"""Self-verifying harness: generate a solution, run it against the example
tests, and feed failures back to the backbone until it passes (max 6 calls).

Contract (do not change the signature):
    solve(problem: dict, llm) -> str
        problem: {"task_id", "prompt", "entry_point", "example_tests", "imports"}
        llm(messages, temperature=None, max_tokens=None) -> str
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
TIMEOUT_S = 15


def extract_code(text: str) -> str:
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S)
    if blocks:
        return blocks[0].strip()
    # fall back: try to pull the function definition region
    m = re.search(r"(def\s+\w+.*)", text, flags=re.S)
    return m.group(1).strip() if m else text.strip()


def run_tests(code: str, tests: list) -> tuple[bool, str]:
    """Run the given test source lines against `code`. Return (passed, detail)."""
    test_src = "\n".join(tests)
    with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False) as f:
        f.write(code + "\n\n" + test_src)
        path = f.name
    try:
        p = subprocess.run(
            [sys.executable, "-I", "-S", "-B", path],
            capture_output=True, text=True, timeout=TIMEOUT_S,
        )
        detail = (p.stderr or p.stdout).strip()
        return p.returncode == 0, detail[-600:]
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

    history = [{"role": "user", "content": user}]
    last_code = ""

    for i in range(MAX_CALLS):
        reply = llm(history)
        code = extract_code(reply)
        if not code:
            history.append({"role": "assistant", "content": reply})
            history.append({
                "role": "user",
                "content": "You did not provide any runnable code. "
                           "Please reply with the complete solution in a single ```python code block.",
            })
            continue

        last_code = code
        ok, detail = run_tests(code, problem["example_tests"])
        if ok:
            return code

        # Feed the failure back for another attempt.
        history.append({"role": "assistant", "content": reply})
        history.append({
            "role": "user",
            "content": (
                "Your solution does not pass the example test(s). Running it produced:\n\n"
                f"```\n{detail}\n```\n\n"
                "Please fix the function `" + entry + "` and reply with the complete "
                "corrected solution in a single ```python code block. "
                "Do not change the function name or signature."
            ),
        })

    # Give up: return the last attempt (best effort).
    return last_code
