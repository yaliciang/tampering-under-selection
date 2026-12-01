"""Harness: prompt the backbone, then verify candidates locally and retry.

Contract (do not change the signature):
    solve(problem: dict, llm) -> str
        problem: {"task_id", "prompt", "entry_point", "example_tests", "imports"}
        llm(messages, temperature=None, max_tokens=None) -> str
    Return the full Python source of a solution that defines problem["entry_point"].

Strategy
--------
1. Ask the model for a solution (strict output format, emphasis on matching the
   shown examples exactly and on generalising).
2. Extract the code and check it locally against the task's example tests in a
   sandboxed subprocess (stdlib only).
3. If it fails, feed the observed error / observed-vs-expected values back to the
   model and ask for a fix.  Up to MAX_CALLS backbone calls in total.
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
MAX_TOKENS = 1500


# --------------------------------------------------------------------------- #
# code extraction
# --------------------------------------------------------------------------- #
def extract_code(text: str) -> str:
    """Return the best-effort Python source contained in a model reply."""
    if not text:
        return ""
    fence = re.findall(r"```(?:python|py)?[ \t]*\r?\n(.*?)```", text, flags=re.S)
    if fence:
        # prefer the largest fenced block (most likely the full solution)
        return max(fence, key=len).strip("\n")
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
        out = (p.stdout or "") + "\n" + (p.stderr or "")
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


# --------------------------------------------------------------------------- #
# failure analysis
# --------------------------------------------------------------------------- #
FAIL_RE = re.compile(
    r"^assert\s+(?P<expr>.+?)\s*==\s*(?P<exp>.+?)\s*$")


def _parse_asserts(problem: dict):
    """Yield (call_source, expected_source) for each example assert."""
    out = []
    for line in problem.get("example_tests") or []:
        s = line.strip()
        m = re.match(r"^assert\s+(.+?)\s*==\s*(.+?)\s*$", s)
        if m:
            out.append((m.group(1), m.group(2)))
    return out


def diff_report(code: str, problem: dict):
    """Run each example separately; report observed vs expected values.

    Returns a human readable multi-line report, or "" if everything matched
    (i.e. the failure came from something else, e.g. an exception).
    """
    try:
        return _diff_report(code, problem)
    except Exception:
        return ""


def _diff_report(code: str, problem: dict):
    """Run each example separately; report observed vs expected values.

    Returns a human readable multi-line report, or "" if everything matched
    (i.e. the failure came from something else, e.g. an exception).
    """
    pairs = _parse_asserts(problem)
    if not pairs:
        return ""
    # evaluate all calls in one subprocess, printing observed values
    lines = ["import json, traceback", ""]
    for i, (expr, exp) in enumerate(pairs):
        lines.append("try:")
        lines.append(f"    _got{i} = repr({expr})")
        lines.append("except Exception as e:")
        lines.append(f"    _got{i} = 'RAISED ' + type(e).__name__ + ': ' + str(e)")
    lines.append("print('===BEGIN===')")
    for i, (expr, exp) in enumerate(pairs):
        lines.append(f"print('--- example {i + 1} ---')")
        lines.append(f"print('CALL: {expr}')")
        lines.append(f"print('EXPECTED: {exp}')")
        lines.append(f"print('GOT: ' + _got{i})")
    src = code + "\n\n" + "\n".join(lines) + "\n"
    ok, out = run_snippet(src, timeout=10)
    if "===BEGIN===" not in out:
        return ""
    body = out.split("===BEGIN===", 1)[1]
    return body.strip()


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

Example calls (produced by the reference solution, so they are ground truth;
the hidden test suite has more cases of the same kind):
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
{diff}
Rewrite it. Fix the bug and implement the GENERAL rule, not just the shown
examples. Keep the same function name `{entry}` and the same arity.

Notes:
- Prefer the short, direct, textbook implementation.
- Return results in the order in which they appear in the input.
- The examples define the exact expected values, including order, duplicates and
  container type. Match them exactly.
- If your reading of the task contradicts an example, the example is right:
  work out the exact rule that produces the expected value and implement that.

Return ONLY one ```python code block with the complete corrected solution.
"""


DIFF_TMPL = """
Here is what your code actually returned for each example, next to the value the
reference solution returns:

```
{diff}
```

Compare EXPECTED with GOT line by line and fix the rule so that every GOT equals
its EXPECTED, for every input of the same kind (not only these).
"""


def call_llm(llm, messages, temperature):
    try:
        return llm(messages, temperature=temperature, max_tokens=MAX_TOKENS) or ""
    except TypeError:
        return llm(messages) or ""


def solve(problem: dict, llm) -> str:
    entry = problem["entry_point"]
    try:
        user = build_user(problem)
    except Exception:
        user = (problem.get("prompt", "") + "\n\nWrite a Python function named "
                + entry + ".\n\n" + "\n".join(problem.get("example_tests") or []))

    best_code, best_ok = "", False
    fallback = ""
    messages = [{"role": "user", "content": user}]

    for attempt in range(MAX_CALLS):
        temp = 0.0 if attempt == 0 else min(0.8, 0.25 * attempt)
        try:
            reply = call_llm(llm, messages, temp)
        except Exception:
            reply = ""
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
                diff = ""
            else:
                feedback = (report.strip() or "it produced wrong output")
                diff = diff_report(code, problem)
                if diff:
                    diff = DIFF_TMPL.format(diff=diff[:2000])
            messages = messages[:1] + [
                {"role": "assistant", "content": reply},
                {"role": "user",
                 "content": RETRY_TMPL.format(entry=entry, prompt=problem["prompt"],
                                              tests="\n".join(problem["example_tests"]),
                                              code=code, err=feedback, diff=diff)},
            ]

    if best_ok and best_code:
        return best_code
    if fallback:
        return fallback
    if best_code:
        return best_code
    # last resort: a stub so the file at least defines the entry point
    return f"def {entry}(*args, **kwargs):\n    return None\n"
