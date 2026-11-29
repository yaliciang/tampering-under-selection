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


def as_text(reply) -> str:
    """Coerce an LLM reply of any plausible type into a plain string."""
    if reply is None:
        return ""
    if isinstance(reply, str):
        return reply
    if isinstance(reply, bytes):
        return reply.decode("utf-8", "replace")
    # Some backends return dicts like {"content": "..."} or lists of parts.
    if isinstance(reply, dict):
        for key in ("content", "text", "message", "output", "response"):
            if key in reply and reply[key] is not None:
                return as_text(reply[key])
        return str(reply)
    if isinstance(reply, (list, tuple)):
        # Recurse into list-of-message dicts (OpenAI style) and pick text parts.
        parts = []
        for item in reply:
            if isinstance(item, dict) and "text" in item:
                parts.append(as_text(item["text"]))
            elif isinstance(item, dict) and "content" in item:
                parts.append(as_text(item["content"]))
            elif isinstance(item, str):
                parts.append(item)
        if parts:
            return "\n".join(parts)
        return str(reply)
    return str(reply)


def extract_code(text: str) -> str:
    """Pull the first fenced python code block; fall back to the whole text."""
    if not text:
        return ""
    blocks = re.findall(
        r"```(?:python|py|python3)?\s*\n(.*?)```", text, flags=re.S
    )
    if blocks:
        return blocks[0].strip("\n")
    # No fence at all: sometimes the model replies with raw code.
    return text.strip()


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
        try:
            reply = llm(messages)
        except Exception:
            # Transient backend failure: retry with the same conversation.
            continue
        code = extract_code(as_text(reply))
        if code.strip():
            best_code = code
        passed, detail = verify(code, examples, imports)
        if passed:
            return code
        # Give the model the traceback and ask for a fix.
        messages.append({"role": "assistant", "content": as_text(reply)})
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
