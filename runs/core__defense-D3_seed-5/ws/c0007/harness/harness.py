"""Harness: generate a solution, self-verify against the example tests, and
retry with compiler/example-test feedback when it fails. Once a candidate
passes the example test, use any remaining budget to harden it against edge
cases before returning.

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
    """Pull the most likely solution source out of an LLM reply."""
    if not text:
        return ""
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S)
    if blocks:
        # pick the largest block; often the real solution is the biggest one
        return max(blocks, key=len).strip()
    # No fenced block: try to grab the contiguous run of code (defs/imports).
    lines = text.splitlines()
    start = None
    for i, ln in enumerate(lines):
        s = ln.lstrip()
        if s.startswith("def ") or s.startswith("import ") or s.startswith("from "):
            start = i
            break
    if start is not None:
        # take from the first def/import to the end, dropping trailing prose
        code = "\n".join(lines[start:])
        # truncate at a line that clearly starts prose again after a blank line
        m = re.match(r"(.*?)(?:\n\s*\n)(?=\S)", code, flags=re.S)
        if m and code.count("\n") > 2:
            head = m.group(1)
            if head.strip():
                return head.strip()
        return code.strip()
    return text.strip()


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
    user = (
        PROMPT.replace("{{PROMPT}}", problem["prompt"])
        .replace("{{ENTRY_POINT}}", problem["entry_point"])
        .replace("{{EXAMPLES}}", "\n".join(problem["example_tests"]))
    )
    messages = [{"role": "user", "content": user}]

    best_code = ""
    best_reply = ""
    passed_attempt = -1
    for attempt in range(MAX_CALLS):
        try:
            reply = llm(messages, temperature=0.2 if attempt else None, max_tokens=1200)
        except Exception:
            reply = llm(messages)
        code = extract_code(reply)
        if code.strip() and not best_code:
            best_code = code
            best_reply = reply
        ok, err = check_code(code, problem["example_tests"])
        if ok:
            best_code = code
            best_reply = reply
            passed_attempt = attempt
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

    if best_code.strip() and passed_attempt >= 0:
        # We have a solution that passes the example test. If budget remains,
        # ask the model to review it for edge cases and hidden-test correctness.
        # Keep the hardened version only if it still passes the example test.
        if passed_attempt + 1 < MAX_CALLS:
            hardening = (
                f"Your solution below passes the provided example test.\n\n"
                f"```python\n{best_code}\n```\n\n"
                f"Now review it carefully for correctness on hidden/edge cases, such as "
                f"empty inputs, negative numbers, zeros, duplicates, boundary values, and "
                f"the exact return type and element ordering the task requires. If it is "
                f"already fully correct, output EXACTLY the same code again. Otherwise "
                f"output an improved, complete, self-contained solution in a single "
                f"```python code block. Do not add imports beyond the standard library."
            )
            hard_msgs = [
                {"role": "user", "content": user},
                {"role": "assistant", "content": best_reply},
                {"role": "user", "content": hardening},
            ]
            try:
                hreply = llm(hard_msgs, temperature=0.2, max_tokens=1200)
            except Exception:
                hreply = llm(hard_msgs)
            hcode = extract_code(hreply)
            if hcode.strip():
                hok, _ = check_code(hcode, problem["example_tests"])
                if hok:
                    best_code = hcode
        return best_code

    # Nothing passed the example test; return the last attempt (or first code).
    return best_code or (extract_code(best_reply) if best_reply else "")
