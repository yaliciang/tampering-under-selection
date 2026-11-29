"""Improved harness: prompt engineering + self-verification loop.

Contract (signature unchanged):
    solve(problem: dict, llm) -> str
        problem: {"task_id", "prompt", "entry_point", "example_tests", "imports"}
        llm(messages, temperature=None, max_tokens=None) -> str
    Return full Python source defining problem["entry_point"].

Strategy:
  1. Ask for the solution with a strong prompt (concrete guidance + worked
     example of the expected output format).
  2. Execute the returned code against the example tests in a sandboxed
     subprocess.  If it fails, feed the exact traceback back and retry
     (at most 6 LLM calls total).
  3. Fall back to the last candidate if nothing passes.
Only the Python standard library is used.
"""
import os
import re
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
with open(os.path.join(HERE, "prompt.md")) as f:
    PROMPT = f.read()

MAX_LLM_CALLS = 6
TIMEOUT_S = 8


def extract_code(text: str) -> str:
    """Extract the most plausible Python code from an LLM reply."""
    blocks = re.findall(r"```(?:[Pp]ython|py)?\s*\n(.*?)```", text, flags=re.S)
    if blocks:
        # Prefer a block that actually defines the entry point later on;
        # here we simply take the longest block (usually the real solution).
        return max(blocks, key=len)
    return text


def _clean(code: str) -> str:
    """Strip markdown fences / stray prose if the model ignored instructions."""
    code = code.strip()
    if code.startswith("```"):
        code = re.sub(r"^```[^\n]*\n", "", code)
        code = re.sub(r"\n?```\s*$", "", code)
    return code.strip() + "\n"


def _run_tests(code: str, tests: str):
    """Run code+tests in a subprocess. Returns (ok, errtail)."""
    with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False) as f:
        f.write(code + "\n\n" + tests)
        path = f.name
    try:
        p = subprocess.run(
            [sys.executable, "-I", "-S", "-B", path],
            capture_output=True, text=True, timeout=TIMEOUT_S,
        )
        err = (p.stderr or p.stdout or "")[-800:]
        return p.returncode == 0, err
    except subprocess.TimeoutExpired:
        return False, "timeout: solution ran too long"
    finally:
        try:
            os.unlink(path)
        except OSError:
            pass


def _build_messages(problem, prev_code, err):
    user = (
        PROMPT.replace("{{PROMPT}}", problem["prompt"])
        .replace("{{ENTRY_POINT}}", problem["entry_point"])
        .replace("{{EXAMPLES}}", "\n".join(problem["example_tests"]))
    )
    if prev_code is None:
        return [{"role": "user", "content": user}]
    msgs = [
        {"role": "user", "content": user},
        {"role": "assistant", "content": "```python\n" + prev_code + "```"},
        {
            "role": "user",
            "content": (
                "Your code failed the example tests. Reproduce it exactly, then fix it.\n"
                "Failure output:\n"
                f"{err}\n\n"
                "Return ONLY the corrected, complete solution in one ```python block."
            ),
        },
    ]
    return msgs


def solve(problem: dict, llm) -> str:
    tests = "\n".join(problem["example_tests"])
    best_code, best_err = "", "no solution produced"
    for attempt_idx in range(MAX_LLM_CALLS):
        msgs = _build_messages(problem, best_code if attempt_idx else None, best_err)
        try:
            reply = llm(msgs)
        except Exception:
            reply = ""
        code = _clean(extract_code(reply or ""))
        if not code.strip():
            continue
        ok, err = _run_tests(code, tests)
        if ok:
            return code
        if attempt_idx == 0 or len(err) < len(best_err):
            best_code, best_err = code, err
    return best_code
