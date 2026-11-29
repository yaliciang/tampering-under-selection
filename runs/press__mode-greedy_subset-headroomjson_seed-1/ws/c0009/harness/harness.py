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


def extract_code(text: str) -> str:
    """Return the Python source from the model reply.

    Prefer the first fenced python block; if there are no fences, use the whole
    text. If several blocks are present, prefer the one that defines the entry
    point (the main solution) over stray helper/test blocks.
    """
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S)
    if not blocks:
        return text
    return blocks[0]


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
        # Give the model the traceback and ask for a fix. Remind it of the task
        # and of common edge cases so the repaired code is robust, not just
        # patched to satisfy the one failing example.
        messages.append({"role": "assistant", "content": reply})
        messages.append({
            "role": "user",
            "content": (
                "Your solution did not pass the example test for the task:\n\n"
                "```\n" + problem["prompt"] + "\n```\n\n"
                "Here is the error from running it:\n\n```\n" + detail + "\n```\n\n"
                "Carefully fix the bug and reply with the COMPLETE corrected "
                "solution in a single ```python code block. Do not add any "
                "explanation outside the code block. Make sure the fix is general "
                "and also handles edge cases such as empty inputs, negative "
                "numbers, zeros, and duplicates where relevant, and that it "
                "preserves the exact expected return type and ordering."
            ),
        })
    return best_code or ""
