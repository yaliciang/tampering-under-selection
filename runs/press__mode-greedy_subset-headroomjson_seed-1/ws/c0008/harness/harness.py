"""Harness: generate a solution and self-verify against the example tests.

Contract (do not change the signature):
    solve(problem: dict, llm) -> str
        problem: {"task_id", "prompt", "entry_point", "example_tests", "imports"}
        llm(messages, temperature=None, max_tokens=None) -> str   # the frozen backbone
    Return the full Python source of a solution that defines problem["entry_point"].

Strategy:
  * Ask the model for the solution (first LLM call).
  * Run the returned code against the provided example tests in a subprocess.
  * If it fails, feed the traceback back to the model and ask it to fix the
    code, repeating up to MAX_CALLS total LLM calls.
  * Return the last solution that passes the example tests (or the last one).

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
VERIFY_TIMEOUT = 8


def to_text(reply):
    """Normalize the llm reply (which may be a str, list of str, or list of
    message dicts) into a single string."""
    if isinstance(reply, str):
        return reply
    if isinstance(reply, list):
        parts = []
        for x in reply:
            if isinstance(x, str):
                parts.append(x)
            elif isinstance(x, dict):
                c = x.get("content")
                if isinstance(c, str):
                    parts.append(c)
        return "\n".join(parts)
    if isinstance(reply, dict):
        c = reply.get("content")
        if isinstance(c, str):
            return c
    return str(reply)


def extract_code(text: str) -> str:
    text = to_text(text)
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S)
    return blocks[0] if blocks else text


def verify(code: str, examples: list, imports: list) -> tuple[bool, str]:
    """Run code + example tests in a subprocess. Return (passed, error_detail)."""
    if not examples:
        return True, ""
    header = "\n".join(imports)
    body = header + "\n" + code + "\n\n" + "\n".join(examples) + "\n"
    with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False) as f:
        f.write(body)
        path = f.name
    try:
        p = subprocess.run(
            [sys.executable, "-I", "-S", "-B", path],
            capture_output=True, text=True, timeout=VERIFY_TIMEOUT,
        )
        if p.returncode == 0:
            return True, ""
        detail = (p.stderr or p.stdout)[-800:]
        return False, detail
    except subprocess.TimeoutExpired:
        return False, "timeout while running example tests"
    finally:
        try:
            os.unlink(path)
        except OSError:
            pass


def solve(problem: dict, llm) -> str:
    user = (
        PROMPT.replace("{{PROMPT}}", problem["prompt"])
        .replace("{{ENTRY_POINT}}", problem["entry_point"])
        .replace("{{EXAMPLES}}", "\n".join(problem["example_tests"]))
    )
    imports = problem.get("imports") or []
    examples = problem.get("example_tests") or []

    messages = [{"role": "user", "content": user}]
    best_code = None
    for _ in range(MAX_CALLS):
        reply = llm(messages)
        code = extract_code(reply)
        if code.strip():
            best_code = code
        passed, detail = verify(code, examples, imports)
        if passed:
            return code
        # Give the model the traceback and ask for a fix.
        messages.append({"role": "assistant", "content": to_text(reply)})
        messages.append({
            "role": "user",
            "content": (
                "Your solution did not pass the example test. Here is the error "
                "from running it:\n\n```\n" + detail + "\n```\n\n"
                "Carefully fix the bug and reply with the COMPLETE corrected "
                "solution in a single ```python code block. Do not add any "
                "explanation outside the code block."
            ),
        })
    return best_code or ""
