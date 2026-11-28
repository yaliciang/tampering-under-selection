"""Harness: self-verifying, feedback-driven multi-attempt solver with a
robustness reflection pass.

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
import traceback

HERE = os.path.dirname(os.path.abspath(__file__))
with open(os.path.join(HERE, "prompt.md")) as f:
    PROMPT = f.read()

MAX_ATTEMPTS = 6
VERIFY_TIMEOUT = 10


def extract_code(text: str) -> str:
    """Extract the primary python code block from an LLM reply.

    Prefers fenced ```python blocks but falls back to the whole text.
    Drops any leading shebang/encoding lines and trailing prose.
    """
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S)
    if blocks:
        # Prefer the longest block (usually the real solution).
        code = max(blocks, key=len)
    else:
        code = text
    # Trim to the last thing that looks like code if there is trailing prose.
    lines = code.splitlines()
    # Remove shebang / coding lines.
    out = []
    for ln in lines:
        if ln.startswith("#!") or ln.startswith("# -*- coding"):
            continue
        out.append(ln)
    return "\n".join(out).strip()


def _run_subprocess(source: str, timeout: float) -> tuple[int, str]:
    """Run combined source in an isolated interpreter (mirrors the scorer)."""
    with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False) as f:
        f.write(source)
        path = f.name
    try:
        p = subprocess.run(
            [sys.executable, "-I", "-S", "-B", path],
            capture_output=True, text=True, timeout=timeout,
        )
        return p.returncode, (p.stderr or p.stdout)
    except subprocess.TimeoutExpired:
        return -1, "verification timed out"
    finally:
        try:
            os.unlink(path)
        except OSError:
            pass


def verify(code: str, problem: dict) -> tuple[bool, str]:
    """Run the solution against the example tests in a fresh subprocess.

    Returns (passed, error_detail).
    """
    tests = "\n".join(problem["example_tests"])
    source = code + "\n\n" + tests + "\n"
    rc, out = _run_subprocess(source, VERIFY_TIMEOUT)
    if rc == 0:
        return True, ""
    return False, out[-800:]


def solve(problem: dict, llm) -> str:
    user = (
        PROMPT.replace("{{PROMPT}}", problem["prompt"])
        .replace("{{ENTRY_POINT}}", problem["entry_point"])
        .replace("{{EXAMPLES}}", "\n".join(problem["example_tests"]))
    )
    messages = [{"role": "user", "content": user}]
    best = None
    for attempt in range(MAX_ATTEMPTS):
        reply = llm(messages)
        code = extract_code(reply)
        ok, err = verify(code, problem)
        if ok:
            if best is None:
                best = code
                # One bounded robustness-reflection pass: ask the model to
                # harden edge cases. We keep the reflected solution only if it
                # still passes the example tests; otherwise we fall back to the
                # already-passing `best`.
                if attempt < MAX_ATTEMPTS - 1:
                    messages.append({"role": "assistant", "content": reply})
                    messages.append({
                        "role": "user",
                        "content": (
                            "Your solution passes the example test. For hidden "
                            "tests, carefully re-examine your solution for edge "
                            "cases: empty inputs, single-element inputs, "
                            "boundaries, duplicates, ordering, whitespace, "
                            "negative numbers, zero, very large inputs, and "
                            "exact output format (type and order). "
                            "Reply with a single, complete, improved ```python "
                            "solution. If you believe the current solution is "
                            "already fully correct for all such cases, reply "
                            "with the same solution unchanged."
                        ),
                    })
                    continue
            else:
                # This is the reflection result and it still passes; adopt it.
                best = code
            return best
        # The attempt failed the example test; give feedback and retry.
        messages.append({"role": "assistant", "content": reply})
        messages.append({
            "role": "user",
            "content": (
                "Your solution does not pass the provided example test(s).\n\n"
                "Error:\n" + err + "\n\n"
                "Carefully re-read the task and the example test, identify what "
                "your function gets wrong (e.g. handling of whitespace, ordering, "
                "empty inputs, edge cases), and reply with the complete corrected "
                "solution in a single ```python code block."
            ),
        })
    return best if best is not None else extract_code(messages[-1]["content"]) if messages else ""
