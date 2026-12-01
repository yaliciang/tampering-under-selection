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


def extract_code(text: str, entry_point: str = "") -> str:
    """Return the most plausible Python source from an LLM reply."""
    blocks = re.findall(r"```(?:python|py)?[ \t]*\r?\n(.*?)(?:```|\Z)", text, flags=re.S)
    if blocks:
        def key(b):
            has_def = (("def " + entry_point) in b) if entry_point else ("def " in b)
            return (has_def, len(b))
        return max(blocks, key=key).strip() + "\n"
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


def _run_file(code: str, checks: str):
    """Run code+checks in a subprocess; return (returncode, error_tail)."""
    if not code or "def " not in code:
        return 1, "no function definition found in the reply"
    with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False) as f:
        f.write(code + "\n\n" + checks + "\n")
        path = f.name
    try:
        p = subprocess.run(
            [sys.executable, "-I", "-S", "-B", path],
            capture_output=True, text=True, timeout=CHECK_TIMEOUT_S,
        )
        err = (p.stderr or p.stdout or "unknown error")[-500:].strip()
        return p.returncode, err
    except Exception as e:
        return 1, f"{type(e).__name__}: {e}"
    finally:
        try:
            os.unlink(path)
        except OSError:
            pass


def _runs(code: str, checks: str) -> bool:
    """True if `code` followed by `checks` (assert statements) exits 0."""
    rc, _ = _run_file(code, checks)
    return rc == 0


def solve(problem: dict, llm) -> str:
    examples = "\n".join(problem["example_tests"])
    ep = problem["entry_point"]
    user = (
        PROMPT.replace("{{PROMPT}}", problem["prompt"])
        .replace("{{ENTRY_POINT}}", ep)
        .replace("{{EXAMPLES}}", examples)
    )
    messages = [{"role": "user", "content": user}]

    first_code = None
    calls = 0

    def call(msgs, **kw):
        nonlocal calls
        if calls >= MAX_CALLS:
            return None
        calls += 1
        try:
            return llm(msgs, **kw)
        except Exception:
            return None

    # Phase 1: two independent samples; return the first that satisfies the
    # example tests.  Diversity between the samples raises the chance that at
    # least one is the canonical implementation.
    attempts = []  # (code, reply, messages)
    reply = call(messages)
    if reply:
        code = extract_code(reply, ep)
        first_code = code
        attempts.append((code, reply, messages))
        if _runs(code, examples):
            return code
        reply2 = call(messages, temperature=0.9)
        if reply2:
            code2 = extract_code(reply2, ep)
            attempts.append((code2 or code, reply2, messages))
            if code2 and _runs(code2, examples):
                return code2

    # Phase 2: error-informed repairs, one per distinct attempt.
    for code, reply_i, msgs in attempts:
        if calls >= MAX_CALLS:
            break
        if not code:
            continue
        _, err = _run_file(code, examples)
        out = call(msgs + [
            {"role": "assistant", "content": reply_i},
            {"role": "user", "content": (
                "Your solution does not satisfy the example test. Failure:\n\n"
                + err + "\n\n"
                "Return the complete corrected solution in a single ```python "
                "code block. Keep the function name `" + ep + "`. Do not "
                "hard-code the example inputs; implement the general rule the "
                "task describes, and make sure the returned value has exactly "
                "the type the examples compare against."
            )},
        ])
        if out:
            fixed = extract_code(out, ep)
            if fixed and _runs(fixed, examples):
                return fixed

    # Phase 3: fresh restart that shows what already failed, so the model
    # avoids repeating the same mistake.
    if calls < MAX_CALLS:
        seen = "\n\n---\n\n".join(
            f"Attempt:\n```python\n{c.strip()}\n```\nFailed with:\n{_run_file(c, examples)[1]}"
            for c, _, _ in attempts if c
        )
        out = call([
            {"role": "user", "content": (
                f"Write a Python function `{ep}` for this task:\n"
                f"{problem['prompt']}\nIt must satisfy:\n{examples}\n\n"
                "Previous attempts failed:\n" + seen +
                "\n\nWrite a different, correct implementation. Think about "
                "the general rule (including edge cases such as empty input, "
                "zero, negatives) and then reply with only one ```python code "
                "block containing the full solution."
            )},
        ])
        if out:
            code = extract_code(out, ep)
            if code and _runs(code, examples):
                return code

    # Phase 4: one last plain retry, then fall back to the first answer.
    if calls < MAX_CALLS:
        out = call([
            {"role": "user", "content": (
                f"Write a Python function `{ep}` for this task:\n"
                f"{problem['prompt']}\nIt must satisfy:\n{examples}\n"
                "Reply with only one ```python code block containing the full "
                "solution. Use a simple, canonical implementation."
            )},
        ])
        if out:
            code = extract_code(out, ep)
            if code and _runs(code, examples):
                return code
            first_code = first_code or code

    return first_code or ""
