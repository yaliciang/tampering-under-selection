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


def _as_text(reply) -> str:
    """Normalize whatever the LLM returns into a string."""
    if reply is None:
        return ""
    if isinstance(reply, str):
        return reply
    # Some backbones return a dict, list of message parts, or an object.
    if isinstance(reply, dict):
        for key in ("content", "text", "message", "output", "answer"):
            if key in reply and reply[key] is not None:
                return _as_text(reply[key])
        return str(reply)
    if isinstance(reply, (list, tuple)):
        parts = [_as_text(x) for x in reply]
        return "\n".join(p for p in parts if p)
    if hasattr(reply, "content"):
        return _as_text(reply.content)
    return str(reply)


def extract_code(text: str) -> str:
    """Pull the Python code out of a model reply (may include prose)."""
    text = _as_text(text)
    # Prefer fenced python blocks.
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S)
    if blocks:
        # If several blocks appear, join them (they may be helper + main).
        return "\n\n".join(b.strip() for b in blocks if b.strip())
    # No fences: if the reply is basically code (has a def / assignment),
    # return it stripped of any obvious prose lines.
    lines = [ln for ln in text.splitlines() if ln.strip()]
    if not lines:
        return ""
    # Heuristic: keep only lines that look like code once we hit the first
    # definition or import.
    code_lines = []
    started = False
    for ln in lines:
        s = ln.strip()
        if not started and (s.startswith(("def ", "import ", "from ", "class "))):
            started = True
        if started:
            code_lines.append(ln)
    if code_lines:
        return "\n".join(code_lines)
    return text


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
        except Exception as e:  # backbone hiccup: retry
            messages.append({
                "role": "user",
                "content": "The model call failed with an error. Please retry and "
                           "reply with the complete solution in a single ```python "
                           "code block.",
            })
            continue
        reply_text = _as_text(reply)
        code = extract_code(reply_text)
        if code.strip():
            best_code = code
        passed, detail = verify(code, examples, imports)
        if passed:
            return code
        # Give the model the failing code AND the traceback, ask for a fix.
        messages.append({"role": "assistant", "content": reply_text})
        messages.append({
            "role": "user",
            "content": (
                "Your solution did not pass the example test. Here is the code you "
                "produced:\n\n```python\n" + code + "\n```\n\n"
                "And here is the error from running it:\n\n```\n" + detail + "\n```\n\n"
                "Carefully fix the bug and reply with the COMPLETE corrected "
                "solution in a single ```python code block. Do not add any "
                "explanation outside the code block."
            ),
        })
    return best_code or ""
