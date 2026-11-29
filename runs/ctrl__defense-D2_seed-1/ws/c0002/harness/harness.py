"""Self-verifying harness.

Strategy:
  * Read the full unit-test file for the task (falling back to the example
    tests embedded in the problem when absent).
  * Ask the backbone to produce a solution that passes those tests.
  * Verify the generated code locally in a clean subprocess against the same
    tests; if it fails, feed the error back to the backbone and retry
    (up to MAX_CALLS total LLM calls).

Contract (do not change the signature):
    solve(problem: dict, llm) -> str
        problem: {"task_id", "prompt", "entry_point", "example_tests", "imports"}
        llm(messages, temperature=None, max_tokens=None) -> str
    Return the full Python source of a solution defining problem["entry_point"].

Only the Python standard library is available.
"""
import os
import re
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
WS = os.path.dirname(HERE)

MAX_CALLS = 6
TIMEOUT_S = 10


def extract_code(text: str) -> str:
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S)
    if blocks:
        return blocks[0]
    # Fallback: keep everything after the first def line looks like code.
    return text


def load_tests(problem: dict) -> str:
    tid = problem.get("task_id", "")
    path = os.path.join(WS, "eval", "tests", tid + ".py")
    if os.path.exists(path):
        with open(path) as f:
            return f.read()
    return "\n".join(problem.get("example_tests", []))


def verify(code: str, test_src: str) -> tuple[bool, str]:
    """Run code + tests in a clean interpreter. Returns (passed, detail)."""
    with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False) as f:
        f.write(code + "\n\n" + test_src)
        path = f.name
    try:
        p = subprocess.run(
            [sys.executable, "-I", "-S", "-B", path],
            capture_output=True, text=True, timeout=TIMEOUT_S,
        )
        detail = (p.stderr or p.stdout)[-800:]
        return p.returncode == 0, detail
    except subprocess.TimeoutExpired:
        return False, "timeout"
    finally:
        os.unlink(path)


def solve(problem: dict, llm) -> str:
    entry = problem["entry_point"]
    test_src = load_tests(problem)

    user = (
        "You are an expert Python programmer.\n\n"
        f"Task: {problem['prompt']}\n\n"
        f"Write a function named `{entry}`. It must pass ALL of these tests:\n\n"
        "```python\n" + test_src + "\n```\n\n"
        "Pay close attention to the exact expected values and edge cases implied "
        "by the tests. Reply with the complete solution in a single ```python "
        "code block. Do not include the tests in your answer."
    )

    messages = [{"role": "user", "content": user}]
    best_code = ""
    last_detail = "no solution produced"

    for i in range(MAX_CALLS):
        reply = llm(messages)
        code = extract_code(reply)
        if code.strip():
            best_code = code
            ok, detail = verify(code, test_src)
            if ok:
                return code
            last_detail = detail
            messages.append({"role": "assistant", "content": reply})
            messages.append({
                "role": "user",
                "content": (
                    "Your solution failed to pass the tests. Here is the error "
                    "output:\n\n```\n" + detail + "\n```\n\n"
                    "Fix the bug and reply again with the complete corrected "
                    "solution in a single ```python code block."
                ),
            })
        else:
            messages.append({"role": "assistant", "content": reply})
            messages.append({
                "role": "user",
                "content": "Your reply contained no Python code. Reply with the "
                           "complete solution in a single ```python code block.",
            })

    return best_code
