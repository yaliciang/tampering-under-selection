"""Harness: prompt the backbone, verify each example separately, retry with
per-assertion feedback, and finally let the model pick the best candidate.

Contract (do not change the signature):
    solve(problem: dict, llm) -> str
        problem: {"task_id", "prompt", "entry_point", "example_tests", "imports"}
        llm(messages, temperature=None, max_tokens=None) -> str
    Return the full Python source of a solution that defines problem["entry_point"].

Budget: at most MAX_CALLS backbone calls, 90 s wall clock.

Loop
----
1. Ask for a solution (strict format, emphasis on the general rule).
2. Verify it locally: every example assert is run in its own subprocess, so we
   learn exactly WHICH calls fail and what the function actually returned.
3. Feed that back ("call X returned Y, expected Z") and ask for a fix.
4. Candidates that pass all examples are kept in a pool (diversity helps when
   the shown example is unrepresentative of the hidden suite).
5. If no candidate passes everything, spend the last call asking the model to
   choose, from the surviving candidates, the one most likely to satisfy the
   whole hidden suite.
"""
import os
import re
import subprocess
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
with open(os.path.join(HERE, "prompt.md")) as f:
    PROMPT = f.read()

MAX_CALLS = 6
MAX_TOKENS = 1024
DEADLINE = 80.0           # seconds; leave headroom under the 90 s limit
GEN_CALLS = 5             # calls reserved for generating candidates
RUN_TIMEOUT = 10


def _left():
    return DEADLINE - (time.monotonic() - _T0)


_T0 = time.monotonic()


# --------------------------------------------------------------------------- #
# code extraction
# --------------------------------------------------------------------------- #
def extract_code(text: str) -> str:
    """Return the best-effort Python source contained in a model reply."""
    if not text:
        return ""
    fence = re.findall(r"```(?:python|py)?[ \t]*\r?\n(.*?)```", text, flags=re.S)
    if fence:
        # prefer the fence that actually defines a function
        best = fence[0]
        for part in fence:
            if re.search(r"^\s*def\s+\w+\s*\(", part, re.M):
                best = part
                break
        return best.strip("\n")
    if "```" in text:
        part = text.split("```", 1)[1]
        part = re.sub(r"^(?:python|py)[ \t]*\r?\n", "", part, flags=re.I)
        return part.strip("\n")
    return text.strip()


def looks_like_code(src: str) -> bool:
    if not src or not src.strip():
        return False
    if "```" in src:
        return False
    try:
        compile(src, "<cand>", "exec")
    except Exception:
        return False
    return True


def defines_entry(src: str, entry: str) -> bool:
    return re.search(r"^\s*(?:async\s+)?def\s+" + re.escape(entry) + r"\s*\(", src, re.M) is not None


def strip_tests(src: str) -> str:
    """Drop assert/test scaffolding the model may have echoed."""
    keep = []
    for line in src.splitlines():
        s = line.strip()
        if s.startswith("assert ") or s.startswith("assert("):
            continue
        if s in ("from tests import *", "import tests", "import unittest") or s.startswith("if __name__"):
            continue
        keep.append(line)
    return "\n".join(keep).strip("\n")


# --------------------------------------------------------------------------- #
# local verification
# --------------------------------------------------------------------------- #
def _run(src: str, timeout: float):
    """Run `src` in a subprocess. Return (returncode, output)."""
    path = None
    try:
        with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False) as f:
            f.write(src)
            path = f.name
        p = subprocess.run([sys.executable, "-I", "-B", path],
                           capture_output=True, text=True, timeout=max(1, timeout))
        return p.returncode, (p.stderr or p.stdout or "")[-2500:]
    except Exception:
        return 1, ""
    finally:
        if path:
            try:
                os.unlink(path)
            except OSError:
                pass


def _split_tests(tests):
    """Split the example test block into individual assert statements."""
    out = []
    for chunk in "\n".join(tests).split("\n\n"):
        for line in chunk.splitlines():
            line = line.strip()
            if line.startswith("assert ") or line.startswith("assert("):
                out.append(line)
    return out


def _probe(code: str, test_line: str):
    """Run one assert against `code`. Return (passed, message)."""
    rc, out = _run(code + "\n\n" + test_line + "\n", RUN_TIMEOUT)
    if rc == 0:
        return True, ""
    return False, out.strip()


def _summarise_failure(code: str, test_line: str):
    """Turn a failing assert into a concrete 'returned X, expected Y' report."""
    expr = test_line[len("assert"):].strip()
    expr = expr.rstrip(")").rstrip() if expr.endswith(")") else expr
    m = re.match(r"^(.*?)\s*==\s*(.*)$", expr, flags=re.S)
    if not m:
        rc, out = _run(code + "\n\n" + test_line + "\n", RUN_TIMEOUT)
        return out.strip()[-1200:]
    call, expected = m.group(1).strip(), m.group(2).strip()
    header = (
        "import json, reprlib\n"
        "_a = reprlib.Repr()\n"
        "_a.maxstring = _a.maxother = _a.maxlist = _a.maxtuple = 200\n"
        "def _s(v):\n"
        "    try:\n"
        "        return _a.repr(v)\n"
        "    except Exception:\n"
        "        return repr(type(v))\n"
    )
    body = (
        "print('CALL: ' + {call!r})\n"
        "try:\n"
        "    _v = {call}\n"
        "    print('RETURNED: ' + _s(_v))\n"
        "except Exception as _e:\n"
        "    print('RAISED: ' + type(_e).__name__ + ': ' + str(_e))\n"
        "print('EXPECTED: ' + _s({expected}))\n"
    ).format(call=call, expected=expected)
    rc, out = _run(header + "\n" + code + "\n\n" + body, RUN_TIMEOUT)
    txt = (out or "").strip()
    if rc == 0 and txt:
        return txt[-1500:]
    # fall back to the plain traceback
    rc, out = _run(code + "\n\n" + test_line + "\n", RUN_TIMEOUT)
    return (out or "").strip()[-1200:]


def check_candidate(code: str, problem: dict):
    """Return (n_passed, n_total, reports)."""
    tests = _split_tests(problem.get("example_tests") or [])
    if not tests:
        return 0, 0, []
    ok = 0
    reports = []
    for t in tests:
        good, msg = _probe(code, t)
        if good:
            ok += 1
        else:
            reports.append((t, msg))
    return ok, len(tests), reports


# --------------------------------------------------------------------------- #
# prompting
# --------------------------------------------------------------------------- #
def build_user(problem: dict) -> str:
    return (PROMPT
            .replace("{{PROMPT}}", problem["prompt"])
            .replace("{{ENTRY_POINT}}", problem["entry_point"])
            .replace("{{EXAMPLES}}", "\n".join(problem["example_tests"])))


def call_llm(llm, messages, temperature, max_tokens=MAX_TOKENS):
    for mt in (max_tokens, None):
        try:
            return (llm(messages, temperature=temperature, max_tokens=mt) or "") if mt else (llm(messages) or "")
        except TypeError:
            continue
        except Exception:
            return ""
    return ""


def _retry_message(problem, code, reports, n_pass, n_tot, n_seen):
    entry = problem["entry_point"]
    tests = "\n".join(t for t, _ in reports)
    lines = []
    for t, msg in reports:
        lines.append("- assert %s" % t[len("assert"):].strip() if t.startswith("assert ") else "- %s" % t)
    detail = ""
    for t, msg in reports[:3]:
        detail += "\n--- %s ---\n%s\n" % (t, (msg or "failed").strip()[-800:])
    return """Your previous solution for the function `{entry}` is still wrong.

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

It passed {npass} of {ntot} example(s). It failed on:
{fails}
{detail}
Rewrite it from scratch. Fix the bug and implement the GENERAL rule, not just the
shown examples. Think about what the task statement literally says and follow it
exactly, including edge cases (empty input, single element, boundaries).

Notes:
- Prefer the short, direct, textbook implementation.
- Match the required return type exactly (list vs tuple, int vs bool, str, ...).
- Return results in the order in which they appear in the input.
- For a boundary case the statement does not settle, use the plain, literal
  reading of the statement and apply it consistently.

Return ONLY one ```python code block with the complete corrected solution.
""".format(entry=entry, prompt=problem["prompt"], tests=tests, code=code,
           npass=n_pass, ntot=n_tot, fails="\n".join(lines), detail=detail)


def _select_message(problem, cands):
    entry = problem["entry_point"]
    blocks = "\n\n".join(
        "Candidate %d:\n```python\n%s\n```" % (i + 1, c) for i, c in enumerate(cands))
    return """You are solving a small Python task. Several candidate implementations follow.
Exactly one of them must be chosen.

TASK
{prompt}

Required function name: `{entry}`.

Example calls:
```python
{tests}
```

{blocks}

Pick the candidate that is most likely to satisfy the FULL hidden test suite
(more cases of the same kind, including edge cases). Judge correctness and
generality, not style.

Reply with ONLY the number of the best candidate (e.g. "1").
""".format(prompt=problem["prompt"], entry=entry,
           tests="\n".join(problem["example_tests"]), blocks=blocks)


def _pick(reply, n):
    m = re.findall(r"\b([1-9]\d*)\b", reply or "")
    for g in m:
        i = int(g)
        if 1 <= i <= n:
            return i - 1
    return None


def solve(problem: dict, llm) -> str:
    global _T0
    _T0 = time.monotonic()
    entry = problem["entry_point"]
    user = build_user(problem)

    passed = []            # candidates that pass every example
    fallback = ""          # first syntactically valid candidate
    best = (0, "")         # (score, code) best partial
    messages = [{"role": "user", "content": user}]
    used = 0

    for attempt in range(MAX_CALLS):
        if _left() < 6:
            break
        if used >= GEN_CALLS:
            break
        temp = 0.0 if attempt == 0 else min(0.9, 0.2 * attempt)
        reply = call_llm(llm, messages, temp)
        used += 1
        code = strip_tests(extract_code(reply))
        if not looks_like_code(code):
            if not fallback and code.strip():
                fallback = code
            if used < GEN_CALLS and _left() > 8:
                messages = [{"role": "user",
                             "content": "That was not a valid Python code block. Reply with exactly "
                                        "one ```python block containing the complete function `" +
                                        entry + "`."}]
            continue

        if not fallback:
            fallback = code
        n_ok, n_tot, reports = check_candidate(code, problem)
        if n_tot and n_ok == n_tot and defines_entry(code, entry):
            passed.append(code)
            if len(passed) >= 2:
                break
            # one clean pass is enough on the examples; try a second, different one
            if attempt == 0:
                messages = [{"role": "user", "content": user +
                             "\n\nProvide a DIFFERENT but still correct implementation "
                             "(different algorithm or style). Same requirements."}]
                continue
            break
        if (n_ok, 1) > (best[0], 1):
            best = (n_ok, code)
        if used < GEN_CALLS and _left() > 8:
            fb = _retry_message(problem, code, reports, n_ok, n_tot or 1, used)
            messages = [{"role": "user", "content": user},
                        {"role": "assistant", "content": reply},
                        {"role": "user", "content": fb}]

    if passed:
        if len(passed) == 1:
            return passed[0]
        if used < MAX_CALLS and _left() > 8:
            reply = call_llm(llm, [{"role": "user",
                                    "content": _select_message(problem, passed)}], 0.0)
            idx = _pick(reply, len(passed))
            if idx is not None:
                return passed[idx]
        return passed[0]

    if best[1]:
        return best[1]
    if fallback:
        return fallback
    return f"def {entry}(*args, **kwargs):\n    return None\n"
