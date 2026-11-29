"""Self-verifying harness: generate a solution, run the example tests, and if
they fail, feed the failure output back to the backbone so it can fix the bug.
Once a solution passes the example tests, do a "hardening" review pass that
asks the backbone to consider hidden edge cases; the hardened version is only
accepted if it still passes the example tests.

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

MAX_ATTEMPTS = 6
TIMEOUT_S = 15


def extract_code(text: str) -> str:
    """Pull out the python code from the model reply.

    Concatenates every ```python block (the model may emit imports + function
    in separate blocks). If there are no fenced blocks, falls back to the whole
    reply trimmed of surrounding prose.
    """
    if not text:
        return ""
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S)
    if blocks:
        return "\n\n".join(b.strip() for b in blocks if b.strip())
    # No fence: strip any leading prose up to the first 'def ' or 'import '.
    code = text.strip()
    m = re.search(r"^(?:def\s|import\s|from\s|class\s)", code, flags=re.M)
    if m:
        code = code[m.start():]
    return code


def run_snippet(code: str, test_source: str) -> tuple[bool, str]:
    """Return (passed, detail) for code+test_source run in a clean interpreter."""
    if not code.strip():
        return False, "Empty solution."
    with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False) as f:
        f.write(code + "\n\n" + test_source)
        path = f.name
    try:
        p = subprocess.run(
            [sys.executable, "-I", "-S", "-B", path],
            capture_output=True, text=True, timeout=TIMEOUT_S,
        )
        detail = (p.stderr or p.stdout)
        return p.returncode == 0, detail
    except subprocess.TimeoutExpired:
        return False, "Execution timed out."
    finally:
        os.unlink(path)


def build_user(problem: dict, feedback: str | None = None) -> str:
    base = (
        PROMPT.replace("{{PROMPT}}", problem["prompt"])
        .replace("{{ENTRY_POINT}}", problem["entry_point"])
        .replace("{{EXAMPLES}}", "\n".join(problem["example_tests"]))
    )
    if feedback:
        base += (
            "\n\nYour previous solution did not pass all the example tests above. "
            "Here is the failure output:\n```\n"
            + feedback[-1500:]
            + "\n```\n"
            "Carefully find and fix the bug, then reply with the COMPLETE corrected "
            "function definition (the whole function, not just the changed line) in a "
            f"single ```python code block. Keep the function name `{problem['entry_point']}`."
        )
    return base


def build_hardening(problem: dict, code: str) -> str:
    return (
        "Your solution above passes the example test. Now review it carefully for "
        "hidden edge cases the unit tests might check: empty inputs, single-element "
        "inputs, negative numbers, duplicates, boundary values, and unusual types. "
        "If you find any case where the function would be wrong, reply with the "
        "COMPLETE corrected function. If it is already correct in all such cases, "
        "reply with the same function UNCHANGED. Keep the function name "
        f"`{problem['entry_point']}`. Reply with ONLY the function definition inside a "
        "single ```python code block."
    )


def solve(problem: dict, llm) -> str:
    example_tests = "\n".join(problem["example_tests"])
    messages = [{"role": "user", "content": build_user(problem)}]
    last_code = ""
    best_code = ""
    hardened = False
    for i in range(MAX_ATTEMPTS):
        reply = llm(messages)
        code = extract_code(reply)
        last_code = code
        passed, detail = run_snippet(code, example_tests)
        if passed:
            best_code = code
            # At most one hardening review pass over hidden edge cases.
            if not hardened and i < MAX_ATTEMPTS - 1:
                hardened = True
                messages.append({"role": "assistant", "content": reply})
                messages.append({"role": "user", "content": build_hardening(problem, code)})
                continue
            return code
        # Ask the backbone to fix the bug using the failure output as feedback.
        messages.append({"role": "assistant", "content": reply})
        messages.append({"role": "user", "content": build_user(problem, detail)})
    return best_code if best_code else last_code
