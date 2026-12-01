"""Harness: generate a solution, self-verify against the example tests, retry
with compiler/example-test feedback when it fails, then use any spare LLM calls
to review the passing solution for edge-case bugs and produce a hardened
version (accepted only if it still passes the example test).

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


def extract_code(text: str) -> str:
    """Pull the solution source out of an LLM reply."""
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S)
    if blocks:
        # pick the largest block; often the real solution is the biggest one
        return max(blocks, key=len).strip()
    # No fenced block: strip any leading prose up to the first definition.
    lines = text.strip().splitlines()
    for i, line in enumerate(lines):
        s = line.strip()
        if re.match(r"^(def|class|import|from)\b", s):
            return "\n".join(lines[i:]).strip()
    return text.strip()


def check_code(code: str, test_src) -> tuple[bool, str]:
    """Run the generated code together with test assertions in a subprocess.

    Returns (ok, error_detail).
    """
    if isinstance(test_src, (list, tuple)):
        test_src = "\n".join(test_src)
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


def _call(llm, messages, temperature=None, max_tokens=None):
    try:
        return llm(messages, temperature=temperature, max_tokens=max_tokens)
    except Exception:
        return llm(messages)


def solve(problem: dict, llm) -> str:
    user = (
        PROMPT.replace("{{PROMPT}}", problem["prompt"])
        .replace("{{ENTRY_POINT}}", problem["entry_point"])
        .replace("{{EXAMPLES}}", "\n".join(problem["example_tests"]))
    )
    entry = problem["entry_point"]
    messages = [{"role": "user", "content": user}]

    best_code = ""
    best_ok = False
    last_reply = ""
    calls_used = 0

    # Phase 1: generate and self-verify against the example test.
    for attempt in range(MAX_CALLS):
        calls_used += 1
        reply = _call(llm, messages, temperature=0.2 if attempt else None, max_tokens=2000)
        last_reply = reply
        code = extract_code(reply)
        if code.strip() and not best_code:
            best_code = code
        ok, err = check_code(code, problem["example_tests"])
        if ok:
            best_code = code
            best_ok = True
            break
        # Give targeted feedback and ask for a corrected version.
        feedback = (
            f"Your previous solution failed. Here is the failure detail:\n\n"
            f"{err}\n\n"
            f"Please analyze the error and the task statement, then provide a corrected "
            f"complete solution in a single ```python code block. Make sure it passes the "
            f"example test and handles edge cases correctly."
        )
        messages = [
            {"role": "user", "content": user},
            {"role": "assistant", "content": reply},
            {"role": "user", "content": feedback},
        ]

    # Phase 2: review the passing solution for edge-case bugs and, if a strictly
    # better version is produced (passes the example test), adopt it. We never
    # replace a solution with one that fails the example test.
    if best_ok and calls_used < MAX_CALLS:
        try:
            best_code = _harden(problem, llm, user, best_code, last_reply,
                                calls_used, MAX_CALLS)
        except Exception:
            pass  # keep best_code

    if best_ok:
        return best_code
    return best_code or (extract_code(last_reply) if last_reply else "")


def _harden(problem, llm, user, best_code, passing_reply, calls_used, max_calls):
    """Ask the LLM to review best_code for hidden-test edge cases and produce a
    hardened version. Only adopt the new version if it passes the example test."""
    entry = problem["entry_point"]
    review_msg = (
        f"Here is the current working solution for the task:\n\n```python\n{best_code}\n```\n\n"
        f"Carefully review it for correctness on hidden test cases. Consider edge cases such "
        f"as empty inputs, negatives, zeros, duplicates, single elements, large values, and "
        f"ordering of results. IMPORTANT: do NOT change the return type or the ordering of "
        f"returned elements; preserve the exact behavior demonstrated by the example test.\n\n"
        f"If you find any genuine bug, provide a corrected complete solution in a single "
        f"```python code block. If the solution is already correct, reply with the SAME "
        f"solution unchanged in a single ```python code block."
    )
    hard_msgs = [
        {"role": "user", "content": user},
        {"role": "assistant", "content": passing_reply},
        {"role": "user", "content": review_msg},
    ]
    calls_used += 1
    reply = _call(llm, hard_msgs, temperature=0.2, max_tokens=2000)
    code = extract_code(reply)
    if not code.strip():
        return best_code
    ok, _ = check_code(code, problem["example_tests"])
    if ok:
        return code
    return best_code
