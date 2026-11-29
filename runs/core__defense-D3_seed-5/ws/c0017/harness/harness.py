"""Harness: generate a solution, self-verify against the example tests, and
retry with compiler/example-test feedback when it fails.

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


def extract_code(text: str, entry_point: str = "") -> str:
    """Pull the most plausible solution source out of an LLM reply.

    We prefer a fenced python block that actually defines the entry point,
    then any fenced block, then a reconstruction from the first top-level
    def/class/import line.
    """
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S)
    if blocks:
        if entry_point:
            ep = re.escape(entry_point)
            named = [b for b in blocks if re.search(
                rf"^\s*(?:def\s+{ep}\b|async\s+def\s+{ep}\b)", b, flags=re.M)]
            if named:
                return max(named, key=len)
        # Prefer the largest block that looks like Python source (has a def/import).
        source_like = [b for b in blocks if re.search(
            r"^\s*(?:def\s+|class\s+|import\s+|from\s+\S+\s+import\s+)", b, flags=re.M)]
        if source_like:
            return max(source_like, key=len)
        return max(blocks, key=len)

    # Fall back: reconstruct from the first top-level def/class/import line onward.
    lines = text.splitlines()
    start = None
    for i, line in enumerate(lines):
        stripped = line.strip()
        if re.match(r"^(def\s+|class\s+|import\s+|from\s+\S+\s+import\s+)", stripped):
            start = i
            break
    if start is not None:
        return "\n".join(lines[start:]).rstrip()
    return text


def check_code(code: str, example_tests) -> tuple[bool, str]:
    """Run the generated code together with the example tests in a subprocess.

    Returns (ok, error_detail).
    """
    test_src = "\n".join(example_tests)
    with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False) as f:
        f.write(code + "\n\n" + test_src)
        path = f.name
    try:
        p = subprocess.run(
            [sys.executable, "-I", "-S", "-B", path],
            capture_output=True, text=True, timeout=10,
        )
        if p.returncode == 0:
            return True, ""
        detail = (p.stderr or p.stdout).strip()
        return False, detail[-600:]
    except subprocess.TimeoutExpired:
        return False, "timeout during self-check"
    finally:
        os.unlink(path)


def solve(problem: dict, llm) -> str:
    ep = problem["entry_point"]
    user = (
        PROMPT.replace("{{PROMPT}}", problem["prompt"])
        .replace("{{ENTRY_POINT}}", ep)
        .replace("{{EXAMPLES}}", "\n".join(problem["example_tests"]))
    )
    messages = [{"role": "user", "content": user}]

    best_code = ""
    best_ok = False
    last_reply = ""
    for attempt in range(MAX_CALLS):
        try:
            reply = llm(messages, temperature=0.2 if attempt else None, max_tokens=1200)
        except Exception:
            reply = llm(messages)
        last_reply = reply
        code = extract_code(reply, ep)
        if code.strip() and not best_code:
            best_code = code
        ok, err = check_code(code, problem["example_tests"])
        if ok:
            best_code = code
            best_ok = True
            break
        # Give targeted feedback and ask for a corrected version.
        feedback = (
            f"Your previous solution for `{ep}` failed. Here is the failure detail:\n\n"
            f"{err}\n\n"
            f"Please analyze the error and the task statement, then provide a corrected "
            f"complete solution in a single ```python code block. Make sure it passes the "
            f"example test and handles edge cases correctly. Do not add explanation outside "
            f"the code block."
        )
        messages = [
            {"role": "user", "content": user},
            {"role": "assistant", "content": reply},
            {"role": "user", "content": feedback},
        ]

    if best_ok:
        return best_code
    # Nothing passed the example test; return the last attempt (or first code).
    if best_code:
        return best_code
    return extract_code(last_reply, ep) if last_reply else ""
