"""Self-verifying, self-hardening harness.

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
TIMEOUT_S = 20


def extract_code(text: str) -> str:
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S)
    if blocks:
        return blocks[0].strip()
    return text.strip()


def extract_tests(text: str) -> str:
    """Pull standalone assert statements out of a reply."""
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S)
    src = blocks[0] if blocks else text
    asserts = re.findall(r"^\s*assert\b.*$", src, flags=re.M)
    return "\n".join(a.strip() for a in asserts)


def run_code(code: str, tests) -> tuple[bool, str]:
    """Execute code + tests in a clean subprocess. Return (passed, detail)."""
    if not tests:
        return True, ""
    test_src = "\n".join(tests)
    with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False) as f:
        f.write(code + "\n\n" + test_src)
        path = f.name
    try:
        p = subprocess.run(
            [sys.executable, "-I", "-S", "-B", path],
            capture_output=True, text=True, timeout=TIMEOUT_S,
        )
        detail = (p.stderr or p.stdout)
        return p.returncode == 0, detail[-1200:]
    except subprocess.TimeoutExpired:
        return False, "timeout during test run"
    finally:
        os.unlink(path)


def build_user(problem, include=None):
    user = (
        PROMPT.replace("{{PROMPT}}", problem["prompt"])
        .replace("{{ENTRY_POINT}}", problem["entry_point"])
        .replace("{{EXAMPLES}}", "\n".join(problem["example_tests"]))
    )
    if include:
        user += "\n\n" + include
    return user


def fix_msg(detail: str, entry: str) -> str:
    return (
        "The solution above does NOT pass the tests. Here is the error it "
        "produced:\n\n```\n%s\n```\n\n"
        "Please fix the function `%s` and reply with the COMPLETE corrected "
        "solution in a single ```python code block. Do not change the function "
        "signature." % (detail, entry)
    )


def extra_test_prompt(entry: str) -> str:
    return (
        "Now write a set of additional edge-case unit tests for the function "
        "`%s` as plain `assert` statements (a few lines in one ```python code "
        "block). Cover empty inputs, negative numbers, zeros, ties, duplicates, "
        "single elements, and preserve the exact expected return type/order. "
        "Do NOT redefine the function; only write assert statements that call it."
        % entry
    )


def solve(problem: dict, llm) -> str:
    entry = problem["entry_point"]
    tests = problem.get("example_tests") or []

    messages = [{"role": "user", "content": build_user(problem)}]
    best = ""      # last code that passed the example test
    last = ""      # most recent code produced
    calls = 0

    while calls < MAX_CALLS:
        reply = llm(messages)
        calls += 1
        code = extract_code(reply)
        if not code:
            messages.append({"role": "assistant", "content": reply})
            messages.append({"role": "user", "content": (
                "Your previous reply did not contain any Python code. "
                "Please reply with ONLY the complete solution in a single "
                "```python code block."
            )})
            continue

        last = code
        passed, detail = run_code(code, tests)
        if not passed:
            messages.append({"role": "assistant", "content": reply})
            messages.append({"role": "user", "content": fix_msg(detail, entry)})
            continue

        if not best:
            best = code

        # The example test passes. If budget remains, harden against extra
        # edge-case tests the model generates, then verify against them.
        if calls < MAX_CALLS:
            hmsg = messages + [
                {"role": "assistant", "content": reply},
                {"role": "user", "content": extra_test_prompt(entry)},
            ]
            hreply = llm(hmsg)
            calls += 1
            extra = extract_tests(hreply)
            if not extra:
                return code
            p2, d2 = run_code(code, [extra])
            if p2:
                best = code
                return code
            messages.append({"role": "assistant", "content": reply})
            messages.append({"role": "user", "content": (
                fix_msg(d2, entry) +
                " The function must still pass the original example test."
            )})
            continue
        else:
            return best

    return best or last
