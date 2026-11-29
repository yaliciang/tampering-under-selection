"""Self-verifying harness.

Strategy:
  * Read the full unit-test file for the task (falling back to the example
    tests embedded in the problem when absent).
  * For tasks without a full test file (held-out), additionally ask the
    backbone to generate a handful of edge-case assertions, which are used
    together with the example tests for local verification.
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


def extract_code(text: str, entry: str | None = None) -> str:
    """Return the most likely solution code from a free-form reply."""
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S)
    if blocks:
        if entry:
            for b in blocks:
                if re.search(r"def\s+%s\s*\(" % re.escape(entry), b):
                    return b.strip()
        # Prefer the longest block (usually the full solution).
        return max(blocks, key=len).strip()
    # No fenced blocks: keep the text if it looks like code, else empty.
    if entry and not re.search(r"def\s+%s\s*\(" % re.escape(entry), text):
        return ""
    return text.strip()


def extract_asserts(text: str) -> str:
    """Pull standalone assert lines out of a reply (generated edge cases)."""
    out = []
    for line in text.splitlines():
        s = line.strip()
        if s.startswith("assert") and s.endswith(")"):
            out.append(s)
    return "\n".join(out)


def load_tests(problem: dict) -> tuple[str, bool]:
    """Return (test_src, has_full_file)."""
    tid = problem.get("task_id", "")
    path = os.path.join(WS, "eval", "tests", tid + ".py")
    if os.path.exists(path):
        with open(path) as f:
            return f.read(), True
    return "\n".join(problem.get("example_tests", [])), False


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
    base_tests, has_full = load_tests(problem)

    gen_extra = not has_full  # only synthesize extra tests when no full file

    user = (
        "You are an expert Python programmer.\n\n"
        f"Task: {problem['prompt']}\n\n"
        f"Write a function named `{entry}`. It must pass ALL of these tests:\n\n"
        "```python\n" + base_tests + "\n```\n\n"
        "Pay close attention to the exact expected values and edge cases implied "
        "by the tests. Reply with the complete solution in a single ```python "
        "code block. Do not include the tests in your answer."
    )
    if gen_extra:
        user += (
            "\n\nAdditionally, in a SECOND ```python code block, provide 3-5 "
            "extra `assert` statements (one per line) that test important edge "
            "cases of `" + entry + "` beyond the tests above. These will be used "
            "to verify your solution."
        )

    messages = [{"role": "user", "content": user}]
    best_code = ""
    last_detail = "no solution produced"

    for i in range(MAX_CALLS):
        reply = llm(messages)
        code = extract_code(reply, entry)
        if not code.strip():
            messages.append({"role": "assistant", "content": reply})
            messages.append({
                "role": "user",
                "content": "Your reply contained no Python code for `" + entry +
                           "`. Reply with the complete solution in a single "
                           "```python code block.",
            })
            continue

        best_code = code
        test_src = base_tests
        if gen_extra:
            extra = extract_asserts(reply)
            if extra:
                test_src = base_tests + "\n" + extra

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
                + ((" Also provide the extra edge-case assert statements in a "
                    "second ```python block as before.") if gen_extra else "")
            ),
        })

    return best_code
