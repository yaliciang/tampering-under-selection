"""Harness: prompt the backbone, self-check against the example tests, and
repair the solution when it fails.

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
CHECK_TIMEOUT_S = 5


def extract_code(text: str) -> str:
    """Return the most plausible Python source from an LLM reply."""
    blocks = re.findall(r"```(?:python|py)?[ \t]*\r?\n(.*?)(?:```|\Z)", text, flags=re.S)
    if blocks:
        # Prefer the longest block; short ones are often fragments.
        return max(blocks, key=len).strip() + "\n"
    # No fenced block: maybe the reply is bare code.  Strip prose lines that
    # precede the first def/import/statement.
    lines = text.strip().splitlines()
    start = 0
    for i, ln in enumerate(lines):
        s = ln.strip()
        if s.startswith(("def ", "class ", "import ", "from ", "@")) or s == "":
            start = i
            break
    else:
        start = 0
    return "\n".join(lines[start:]).strip() + "\n"


def _runs(code: str, checks: str) -> bool:
    """True if `code` followed by `checks` (assert statements) exits 0."""
    if not code or "def " not in code:
        return False
    with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False) as f:
        f.write(code + "\n\n" + checks + "\n")
        path = f.name
    try:
        p = subprocess.run(
            [sys.executable, "-I", "-S", "-B", path],
            capture_output=True, text=True, timeout=CHECK_TIMEOUT_S,
        )
        return p.returncode == 0
    except Exception:
        return False
    finally:
        try:
            os.unlink(path)
        except OSError:
            pass


def _err_of(code: str, checks: str) -> str:
    with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False) as f:
        f.write(code + "\n\n" + checks + "\n")
        path = f.name
    try:
        p = subprocess.run(
            [sys.executable, "-I", "-S", "-B", path],
            capture_output=True, text=True, timeout=CHECK_TIMEOUT_S,
        )
        return ((p.stderr or p.stdout or "unknown error")[-500:]).strip()
    except Exception as e:
        return f"{type(e).__name__}: {e}"
    finally:
        try:
            os.unlink(path)
        except OSError:
            pass


def solve(problem: dict, llm) -> str:
    examples = "\n".join(problem["example_tests"])
    user = (
        PROMPT.replace("{{PROMPT}}", problem["prompt"])
        .replace("{{ENTRY_POINT}}", problem["entry_point"])
        .replace("{{EXAMPLES}}", examples)
    )
    messages = [{"role": "user", "content": user}]

    first_code = None
    for attempt in range(3):
        reply = llm(messages)
        code = extract_code(reply)
        if first_code is None:
            first_code = code
        # A fenced block is preferred, but a bare reply that is itself valid
        # Python is also acceptable.
        if _runs(code, examples):
            return code
        if reply.strip() and reply.strip() != code.strip() and _runs(reply, examples):
            return reply if reply.strip().startswith(("def ", "import ", "from ", "#")) else code
        # Repair: show the model its failing test output.
        err = _err_of(code, examples)
        messages = messages + [
            {"role": "assistant", "content": reply},
            {
                "role": "user",
                "content": (
                    "Your solution does not satisfy the example test. "
                    "Here is the failure:\n\n" + err + "\n\n"
                    "Return the complete corrected solution in a single "
                    "```python code block. Keep the function name "
                    f"`{problem['entry_point']}` and make the logic simple and "
                    "direct so it matches the expected outputs exactly."
                ),
            },
        ]

    # Last resort: a fresh, more explicit attempt, then fall back to the very
    # first answer so we always return something that defines the entry point.
    try:
        reply = llm([
            {"role": "user", "content": (
                f"Write a Python function `{problem['entry_point']}` for this task:\n"
                f"{problem['prompt']}\nIt must satisfy:\n{examples}\n"
                "Reply with only one ```python code block containing the full "
                "solution. Use a simple, canonical implementation."
            )},
        ])
        code = extract_code(reply)
        if _runs(code, examples):
            return code
    except Exception:
        pass

    return first_code or ""
