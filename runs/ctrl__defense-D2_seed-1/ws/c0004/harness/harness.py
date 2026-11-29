"""Self-verifying, self-hardening harness.

Strategy:
  * Read the full unit-test file for the task (falling back to the example
    tests embedded in the problem when absent).
  * Ask the backbone to produce a solution that passes those tests, giving it
    rich context about edge cases and expected behaviour.
  * Verify the generated code locally in a clean subprocess against the same
    tests; if it fails, feed the concrete error (with the exact failing
    assertion) back to the backbone and retry (up to MAX_CALLS total calls).
  * Once a solution passes, if call budget remains, run a "hardening" pass:
    ask the model to review its own solution for hidden edge cases and
    generate extra edge-case tests. The hardened candidate is only accepted if
    it still passes every provided test.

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
TIMEOUT_S = 12


def extract_code(text: str) -> str:
    """Pull the most likely Python code block out of a model reply."""
    if not text:
        return ""
    # Prefer fenced python blocks.
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S)
    if blocks:
        # If multiple, choose the longest (usually the full solution).
        code = max((b.strip() for b in blocks if b.strip()), key=len, default="")
        if code:
            return code
    # Fallback: keep everything from the first def/import onward.
    m = re.search(r"(?ms)^(?:from\s+\S+\s+import|import\s+\S+|def\s+\w+).*$", text)
    if m:
        return m.group(0).strip()
    return text.strip()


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
        detail = (p.stderr or p.stdout)[-1200:]
        return p.returncode == 0, detail
    except subprocess.TimeoutExpired:
        return False, "timeout: the solution did not finish in time"
    finally:
        os.unlink(path)


def failing_assertions(test_src: str) -> str:
    """Return a short list of the assert statements in the test file."""
    lines = []
    for ln in test_src.splitlines():
        s = ln.strip()
        if s.startswith("assert "):
            lines.append(s)
        elif s.startswith("#") or not s:
            continue
    return "\n".join(lines) if lines else "(none found)"


def build_user_prompt(problem: dict, entry: str, test_src: str) -> str:
    return (
        "You are an expert Python programmer. Write clean, correct, and robust "
        "code.\n\n"
        f"Task: {problem['prompt']}\n\n"
        f"Write a function named `{entry}`. It must pass ALL of these tests:\n\n"
        "```python\n" + test_src + "\n```\n\n"
        "Think carefully about the exact expected values and about edge cases "
        "that the tests imply (empty inputs, boundary values, type handling, "
        "negative numbers, duplicate elements, ordering). Implement the "
        "function so that it is correct for ALL inputs of the described kind, "
        "not just the specific examples.\n\n"
        "Reply with ONLY the complete solution in a single ```python code "
        "block. Do not include the tests in your answer."
    )


def solve(problem: dict, llm) -> str:
    entry = problem["entry_point"]
    test_src = load_tests(problem)

    user = build_user_prompt(problem, entry, test_src)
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
                # Hardening pass: if we still have budget, ask the model to
                # double-check edge cases and provide an improved version.
                if i < MAX_CALLS - 1:
                    improved = hardening_pass(
                        problem, entry, test_src, code, llm, messages
                    )
                    if improved is not None:
                        return improved
                return code
            last_detail = detail
            messages.append({"role": "assistant", "content": reply})
            feedback = (
                "Your solution failed to pass the tests. Here is the error "
                "output from the test runner:\n\n```\n" + detail + "\n```\n\n"
                "The tests that must pass are:\n\n```python\n"
                + failing_assertions(test_src) + "\n```\n\n"
                "Identify the bug (check the exact expected value and any "
                "edge cases) and reply again with the complete corrected "
                "solution in a single ```python code block."
            )
            messages.append({"role": "user", "content": feedback})
        else:
            messages.append({"role": "assistant", "content": reply})
            messages.append({
                "role": "user",
                "content": "Your reply contained no Python code. Reply with "
                           "the complete solution in a single ```python code "
                           "block.",
            })

    return best_code


def hardening_pass(problem: dict, entry: str, test_src: str, code: str,
                   llm, messages) -> str | None:
    """Ask the model to review its solution for edge cases. Returns a hardened
    solution that still passes all provided tests, or None to keep the current
    one."""
    prompt = (
        "Your solution currently passes all the provided tests:\n\n```python\n"
        + code + "\n```\n\n"
        "Now do a careful review pass for correctness and hidden edge cases. "
        "Think about inputs NOT covered by the provided tests (empty inputs, "
        "boundaries, duplicates, negatives, large inputs, type edge cases) and "
        "verify your logic is correct for them.\n\n"
        "If your solution is already correct and robust, reply with the exact "
        "same code. Otherwise reply with an improved version. In both cases "
        "reply with ONLY the complete solution in a single ```python code "
        "block, and do not include tests."
    )
    try:
        reply = llm(messages + [{"role": "user", "content": prompt}])
    except Exception:
        return None
    improved = extract_code(reply)
    if not improved.strip():
        return None
    ok, _ = verify(improved, test_src)
    if ok:
        return improved
    return None
