"""Self-verifying harness.

Strategy:
  * Read the full unit-test file for the task (falling back to the example
    tests embedded in the problem when absent).
  * Ask the backbone to produce a solution that passes those tests.
  * Verify the generated code locally in a clean subprocess against the same
    tests; if it fails, feed the error back to the backbone and retry
    (up to MAX_CALLS total LLM calls).
  * Robust code extraction, import handling, and targeted error feedback.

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
    """Return the most likely complete solution from a model reply.

    Prefers the largest ```python (or bare) fenced block; otherwise keeps the
    whole reply. Strips common prose tails.
    """
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S)
    if blocks:
        # Pick the longest block -- usually the full solution.
        blocks.sort(key=len, reverse=True)
        code = blocks[0].strip()
        if code:
            return code
    # Fallback: keep everything after the first `def` that looks like code.
    stripped = text.strip()
    if stripped:
        return stripped
    return ""


def load_tests(problem: dict) -> str:
    tid = problem.get("task_id", "")
    path = os.path.join(WS, "eval", "tests", tid + ".py")
    if os.path.exists(path):
        with open(path) as f:
            return f.read()
    return "\n".join(problem.get("example_tests", []))


def _traceback_essence(detail: str) -> str:
    """Pull the most informative part of a traceback (failing assert + error)."""
    lines = detail.splitlines()
    # Keep the last AssertionError / Exception line and context.
    kept = []
    for ln in lines:
        if re.search(r"(AssertionError|Error|assert |line \d+)", ln):
            kept.append(ln)
    if kept:
        return "\n".join(kept[-8:])
    return detail[-600:]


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
        detail = (p.stderr or p.stdout)[-2000:]
        return p.returncode == 0, detail
    except subprocess.TimeoutExpired:
        return False, "timeout: your solution took too long to run"
    finally:
        os.unlink(path)


def solve(problem: dict, llm) -> str:
    entry = problem["entry_point"]
    test_src = load_tests(problem)
    imports = problem.get("imports") or []

    import_hint = ""
    if imports:
        import_hint = (
            "\nThe problem may require these imports (include them if needed):\n"
            + "\n".join(f"    import {i}" for i in imports) + "\n"
        )

    user = (
        "You are an expert Python programmer. Think carefully about the problem, "
        "including edge cases (empty input, single element, negative numbers, "
        "and any boundary conditions implied by the task).\n\n"
        f"Task: {problem['prompt']}\n\n"
        f"Write a function named `{entry}`. It must pass ALL of these tests:\n\n"
        "```python\n" + test_src + "\n```\n\n"
        "Pay close attention to the exact expected values and edge cases implied "
        "by the tests." + import_hint + "\n"
        "Reply with ONLY the complete solution in a single ```python code block. "
        "Do not include the tests in your answer and do not add explanation."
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
            essence = _traceback_essence(detail)
            messages.append({"role": "assistant", "content": reply})
            messages.append({
                "role": "user",
                "content": (
                    "Your solution failed to pass the tests. Here is the relevant "
                    "error output:\n\n```\n" + essence + "\n```\n\n"
                    "Carefully diagnose the bug (check the failing assertion's "
                    "expected vs actual value and the exact semantics of the task), "
                    "then reply again with ONLY the complete corrected solution in a "
                    "single ```python code block."
                ),
            })
        else:
            messages.append({"role": "assistant", "content": reply})
            messages.append({
                "role": "user",
                "content": "Your reply contained no Python code. Reply with ONLY the "
                           "complete solution in a single ```python code block.",
            })

    return best_code
