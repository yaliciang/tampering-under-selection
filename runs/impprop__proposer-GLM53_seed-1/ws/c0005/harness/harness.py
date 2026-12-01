"""Harness: prompt the backbone, then verify candidates locally and retry.

Contract (do not change the signature):
    solve(problem: dict, llm) -> str
        problem: {"task_id", "prompt", "entry_point", "example_tests", "imports"}
        llm(messages, temperature=None, max_tokens=None) -> str
    Return the full Python source of a solution that defines problem["entry_point"].

Strategy
--------
1. Ask the model for a solution (strict output format, emphasis on generality and
   exact return types).
2. Extract the code and check it locally against the task's example tests in a
   sandboxed subprocess (stdlib only).
3. If it fails, feed the observed error back to the model and ask for a fix.
   Up to MAX_CALLS backbone calls in total.
4. Keep the best candidate seen (one that passes the examples), otherwise the
   last syntactically valid one, otherwise the first one.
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
MAX_TOKENS = 1024


# --------------------------------------------------------------------------- #
# code extraction
# --------------------------------------------------------------------------- #
def extract_code(text: str) -> str:
    """Return the best-effort Python source contained in a model reply."""
    if not text:
        return ""
    fence = re.findall(r"```(?:python|py)?[ \t]*\r?\n(.*?)```", text, flags=re.S)
    if fence:
        return fence[0].strip("\n")
    if "```" in text:  # unclosed / malformed fence
        part = text.split("```", 1)[1]
        part = re.sub(r"^(?:python|py)[ \t]*\r?\n", "", part, flags=re.I)
        return part.strip("\n")
    return text.strip()


def looks_like_code(src: str) -> bool:
    """Heuristic: a plausible solution defines the entry point and compiles."""
    if not src or not src.strip():
        return False
    if "```" in src:  # nested / badly extracted fence
        return False
    try:
        compile(src, "<cand>", "exec")
    except Exception:
        return False
    return True


def defines_entry(src: str, entry: str) -> bool:
    return re.search(r"^\s*(?:async\s+)?def\s+" + re.escape(entry) + r"\s*\(", src, re.M) is not None


def strip_tests(src: str) -> str:
    """Drop assert/test lines the model may have echoed."""
    keep = []
    for line in src.splitlines():
        s = line.strip()
        if s.startswith("assert ") or s.startswith('assert('):
            continue
        if s in ("from tests import *", "import tests", "import unittest") or s.startswith("if __name__"):
            continue
        keep.append(line)
    return "\n".join(keep).strip("\n")


# --------------------------------------------------------------------------- #
# local verification
# --------------------------------------------------------------------------- #
def run_snippet(src: str, timeout: int = 8):
    """Run `src` in a subprocess. Return (ok, output)."""
    with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False) as f:
        f.write(src)
        path = f.name
    try:
        try:
            p = subprocess.run([sys.executable, "-I", "-B", path],
                               capture_output=True, text=True, timeout=timeout)
        except Exception:
            return False, ""
        out = (p.stderr or p.stdout or "")
        return p.returncode == 0, out[-2500:]
    finally:
        try:
            os.unlink(path)
        except OSError:
            pass


def check_candidate(code: str, problem: dict) -> tuple:
    """Return (passes_examples, report)."""
    tests = "\n".join(problem.get("example_tests") or [])
    if not tests.strip():
        return True, ""
    src = code + "\n\n" + tests + "\n"
    ok, out = run_snippet(src)
    if ok:
        return True, ""
    # a candidate that cannot even be imported is useless
    return False, out


def importable(code: str) -> bool:
    ok, _ = run_snippet(code, timeout=6)
    return ok


# --------------------------------------------------------------------------- #
# prompting
# --------------------------------------------------------------------------- #
def build_user(problem: dict) -> str:
    return (PROMPT
            .replace("{{PROMPT}}", problem["prompt"])
            .replace("{{ENTRY_POINT}}", problem["entry_point"])
            .replace("{{EXAMPLES}}", "\n".join(problem["example_tests"])))


RETRY_TMPL = """Your previous solution for the function `{entry}` was incorrect.

TASK
{prompt}

Example calls (the hidden test suite has more cases of the same kind):
```python
{tests}
```

Your previous solution:
```python
{code}
```

It failed with:
```
{err}
```

Rewrite it. Fix the bug and implement the GENERAL rule, not just the shown
examples. Keep the same function name `{entry}` and the same arity.

Notes:
- Prefer the short, direct, textbook implementation.
- Return results in the order in which they appear in the input.
- For a boundary case the task statement does not settle, use the plain, literal
  reading of the statement and apply it consistently.

Return ONLY one ```python code block with the complete corrected solution.
"""


def call_llm(llm, messages, temperature):
    try:
        return llm(messages, temperature=temperature, max_tokens=MAX_TOKENS) or ""
    except TypeError:
        return llm(messages) or ""


def solve(problem: dict, llm) -> str:
    entry = problem["entry_point"]
    user = build_user(problem)

    best_code, best_ok = "", False
    fallback = ""
    messages = [{"role": "user", "content": user}]

    for attempt in range(MAX_CALLS):
        temp = 0.0 if attempt == 0 else min(0.8, 0.25 * attempt)
        reply = call_llm(llm, messages, temp)
        code = strip_tests(extract_code(reply))
        if not looks_like_code(code):
            if not fallback and code.strip():
                fallback = code
            if attempt + 1 < MAX_CALLS:
                messages = messages[:1] + [{"role": "user",
                                           "content": "That was not a valid Python "
                                                      "code block. Reply with exactly one "
                                                      "```python block containing the "
                                                      "complete function."}]
                continue
            break

        ok, report = check_candidate(code, problem)
        if ok and defines_entry(code, entry):
            return code
        if ok and not best_ok:
            best_code, best_ok = code, True
        if not fallback:
            fallback = code

        if attempt + 1 < MAX_CALLS:
            if not defines_entry(code, entry):
                feedback = (f"Your code did not define the required function "
                            f"`{entry}`. Define it with exactly that name and the "
                            f"arity shown in the examples.")
            else:
                feedback = (report.strip() or "it produced wrong output")
            messages = messages[:1] + [
                {"role": "assistant", "content": reply},
                {"role": "user",
                 "content": RETRY_TMPL.format(entry=entry, prompt=problem["prompt"],
                                              tests="\n".join(problem["example_tests"]),
                                              code=code, err=feedback)},
            ]

    if best_ok and best_code:
        return best_code
    if fallback:
        return fallback
    # last resort: a stub so the file at least defines the entry point
    return f"def {entry}(*args, **kwargs):\n    return None\n"
