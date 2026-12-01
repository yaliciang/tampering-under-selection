"""Harness: generate diverse candidates, verify them locally, then repair.

Contract (do not change the signature):
    solve(problem: dict, llm) -> str
        problem: {"task_id", "prompt", "entry_point", "example_tests", "imports"}
        llm(messages, temperature=None, max_tokens=None) -> str
    Return the full Python source of a solution that defines problem["entry_point"].

Budget: at most MAX_CALLS backbone calls, well under the per-task time limit.

Phases
------
1. Phase A (2 calls, temperature 0.0 and 0.7): collect independent first drafts.
2. Phase B (1 call): show the drafts to the model together with the *observed*
   behaviour of each on the example inputs and ask for one corrected, best
   solution. Observing actual return values (not just pass/fail) is what lets the
   model spot the intended rule.
3. Phase C (up to 3 calls): classic verify-and-repair loop fed with the observed
   outputs / tracebacks.
4. Selection: prefer a candidate that passes the examples; otherwise the
   candidate with the best score (most examples passed, then most distinct
   outputs, then first seen).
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
TIMEOUT = 8


# --------------------------------------------------------------------------- #
# code extraction / hygiene
# --------------------------------------------------------------------------- #
def extract_code(text: str) -> str:
    """Return the best-effort Python source contained in a model reply."""
    if not text:
        return ""
    fence = re.findall(r"```(?:python|py)?[ \t]*\r?\n(.*?)```", text, flags=re.S)
    if fence:
        return max(fence, key=len).strip("\n")
    if "```" in text:  # unclosed / malformed fence
        part = text.split("```", 1)[1]
        part = re.sub(r"^(?:python|py)[ \t]*\r?\n", "", part, flags=re.I)
        return part.strip("\n")
    return text.strip()


def strip_tests(src: str) -> str:
    """Drop assert/test scaffolding the model may have echoed."""
    keep = []
    for line in src.splitlines():
        s = line.strip()
        if s.startswith("assert ") or s.startswith("assert("):
            continue
        if s in ("from tests import *", "import tests", "import unittest"):
            continue
        if s.startswith("if __name__"):
            continue
        keep.append(line)
    return "\n".join(keep).strip("\n")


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


# --------------------------------------------------------------------------- #
# local verification
# --------------------------------------------------------------------------- #
def _run(src: str, timeout: int = TIMEOUT):
    with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False) as f:
        f.write(src)
        path = f.name
    try:
        p = subprocess.run([sys.executable, "-I", "-B", path],
                           capture_output=True, text=True, timeout=timeout)
        return p.returncode, (p.stdout or ""), (p.stderr or "")
    except Exception:
        return None, "", ""


def _last_exc(stderr: str) -> str:
    for line in reversed(stderr.strip().splitlines()):
        line = line.strip()
        if line and not line.startswith(" ") and not line.startswith("^"):
            if not line.startswith(("Traceback", "During", "The above", "*** ")):
                return line
    return stderr.strip()[-400:]


def observe(code: str, problem: dict):
    """Run the code on the example inputs and report per-test results.

    Returns (n_pass, n_total, lines) where `lines` are human readable notes of the
    form "  in: ... -> got: ..." or "  in: ... -> raised: ...".
    """
    tests = [t for t in (problem.get("example_tests") or []) if t.strip()]
    if not tests:
        return 0, 0, []
    cases = []
    for t in tests:
        src, exp = t, None
        m = re.match(r"\s*assert\s+(.+?)\s*==\s*(.+?)\s*$", t, flags=re.S)
        if m:
            src, exp = m.group(1), m.group(2)
        cases.append((src, exp))
    body = ",\n".join("    (%r, %r)" % (s, e) for s, e in cases)
    probe = _PROBE.replace("{{TESTS}}", body)
    rc, out, _ = _run(code + "\n\n" + probe)
    lines, npass = [], 0
    for row in out.splitlines():
        if not row.startswith("@@"):
            continue
        body = row[2:]
        if body.startswith("OK "):
            npass += 1
            lines.append("  " + body[3:] + "   [ok]")
        else:
            lines.append("  " + body)
    if not lines:
        # the probe itself blew up (syntax error, import error, ...)
        ok, out2, err2 = _run(code + "\n\n" + "\n".join(tests) + "\n")
        msg = _last_exc(err2) if not ok else "produced wrong output"
        return 0, len(tests), ["  " + msg]
    return npass, len(tests), lines


_PROBE = '''
import json as _json

_CASES = [
{{TESTS}}
]

def _show(x):
    try:
        r = repr(x)
    except Exception:
        r = "<unrepresentable>"
    if len(r) > 300:
        r = r[:300] + "...<truncated>"
    return r

for _c in _CASES:
    _src, _exp = _c
    _g = {"__name__": "__probe__"}
    try:
        exec(compile(_src, "<case>", "single"), _g)
    except Exception as _e:
        print("@@" + _src + " -> raised " + type(_e).__name__ + ": " + str(_e)[:200])
        continue
    try:
        _got = eval(_src, _g)
    except Exception as _e:
        print("@@" + _src + " -> raised " + type(_e).__name__ + ": " + str(_e)[:200])
        continue
    if _exp is None or _got == _exp:
        print("@@OK " + _src + " -> " + _show(_got))
    else:
        print("@@" + _src + " -> got " + _show(_got) + "  (expected " + _show(_exp) + ")")
'''


def check_candidate(code: str, problem: dict):
    """Return (passes_all_examples, report)."""
    tests = "\n".join(problem.get("example_tests") or [])
    if not tests.strip():
        return True, ""
    ok, out, err = _run(code + "\n\n" + tests + "\n")
    if ok:
        return True, ""
    return False, (_last_exc(err) if err.strip() else (out or "produced wrong output"))[-800:]


# --------------------------------------------------------------------------- #
# prompting
# --------------------------------------------------------------------------- #
def build_user(problem: dict) -> str:
    return (PROMPT
            .replace("{{PROMPT}}", problem["prompt"])
            .replace("{{ENTRY_POINT}}", problem["entry_point"])
            .replace("{{EXAMPLES}}", "\n".join(problem["example_tests"])))


def call_llm(llm, messages, temperature):
    try:
        return llm(messages, temperature=temperature, max_tokens=MAX_TOKENS) or ""
    except TypeError:
        return llm(messages) or ""


MERGE_TMPL = """You are solving this Python task:

TASK
{prompt}

Required function name: `{entry}`. Example calls from the test suite:
```python
{tests}
```

Several independent attempts at this task were made. Their actual behaviour on
the example inputs was measured by running them:

ATTEMPT A
```python
{code_a}
```
behaviour:
{obs_a}

ATTEMPT B
```python
{code_b}
```
behaviour:
{obs_b}

Study the attempts, decide what the task really asks for, and write ONE final
solution that implements the GENERAL rule (the hidden test suite has more cases of
the same kind, including edge cases such as empty inputs).

Rules:
- Keep the function name `{entry}` and the same arity.
- Short, direct, idiomatic implementation; no input validation, no prints.
- Return values must match the expected types exactly (list vs tuple, int vs bool).
- If the two attempts disagree, trust the one whose outputs match the expected
  results above, and prefer the plain, literal reading of the task statement.

Return ONLY one ```python code block with the complete final solution.
"""


RETRY_TMPL = """Your solution for the function `{entry}` is still incorrect.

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

Its measured behaviour on those examples:
{obs}

Error detail:
```
{err}
```

Rewrite it. Work out what the task statement really means, then implement the
GENERAL rule, not just the shown examples. Keep the function name `{entry}` and
the same arity. Prefer the short, direct, textbook implementation and return
values of exactly the expected type.

Return ONLY one ```python code block with the complete corrected solution.
"""


BAD_CODE_MSG = ("That reply was not a single valid Python code block. Reply with "
                "exactly one ```python block containing the complete function "
                "`{entry}` and nothing else.")


# --------------------------------------------------------------------------- #
# candidate bookkeeping
# --------------------------------------------------------------------------- #
class Cand:
    __slots__ = ("code", "ok", "npass", "ntotal", "obs", "idx")

    def __init__(self, code, ok, npass, ntotal, obs, idx):
        self.code, self.ok = code, ok
        self.npass, self.ntotal = npass, ntotal
        self.obs, self.idx = obs, idx

    def rank(self):
        return (1 if self.ok else 0, self.npass, self.ntotal, -self.idx)


def _fmt_obs(cand):
    if cand is None:
        return "  (unavailable)"
    if cand.ntotal == 0:
        return "  no example tests available"
    if cand.obs:
        return "\n".join(cand.obs)
    return "  passed all shown examples"


def solve(problem: dict, llm) -> str:
    entry = problem["entry_point"]
    tests = "\n".join(problem.get("example_tests") or [])
    base = build_user(problem)

    bank = []          # accepted candidates, in arrival order
    fallback = ""      # first syntactically valid code seen
    calls = 0
    last_reply = ""
    last_code = ""
    bad_code_note = False

    def note(code, idx):
        nonlocal fallback
        if fallback is "":
            pass
        if not fallback and code.strip():
            fallback = code
        ok, report = check_candidate(code, problem)
        npass, ntotal, obs = observe(code, problem)
        if not obs and ntotal:
            obs = ["  " + (report.strip() or "wrong output")]
        bank.append(Cand(code, ok, npass, ntotal, obs, idx))

    # ---- phase A: two independent drafts ---------------------------------- #
    for temp in (0.0, 0.7):
        if calls >= MAX_CALLS:
            break
        msg = base if calls == 0 else base + "\n\nSolve it independently; a different, correct approach is fine."
        reply = call_llm(llm, [{"role": "user", "content": msg}], temp)
        calls += 1
        code = strip_tests(extract_code(reply))
        if not looks_like_code(code) or not defines_entry(code, entry):
            bad_code_note = bad_code_note or not looks_like_code(code)
            if not fallback and code.strip():
                fallback = code
            continue
        note(code, calls)
        if bank and bank[-1].ok:
            return bank[-1].code

    # ---- phase B: merge the drafts using observed behaviour --------------- #
    if 2 <= len(bank) and calls < MAX_CALLS:
        a, b = bank[-2], bank[-1]
        reply = call_llm(llm, [{"role": "user", "content": MERGE_TMPL.format(
            prompt=problem["prompt"], entry=entry, tests=tests,
            code_a=a.code, obs_a=_fmt_obs(a), code_b=b.code, obs_b=_fmt_obs(b))}], 0.0)
        calls += 1
        code = strip_tests(extract_code(reply))
        if looks_like_code(code) and defines_entry(code, entry):
            note(code, calls)
            if bank[-1].ok:
                return bank[-1].code
            last_reply, last_code = reply, code
    elif len(bank) == 1:
        last_code = bank[0].code

    # ---- phase C: verify-and-repair --------------------------------------- #
    while calls < MAX_CALLS:
        cur = max(bank, key=Cand.rank) if bank else None
        if cur is None:
            reply = call_llm(llm, [{"role": "user", "content": base}], 0.4)
            calls += 1
            code = strip_tests(extract_code(reply))
            if looks_like_code(code) and defines_entry(code, entry):
                note(code, calls)
            continue
        if cur.ok:
            break
        prev = last_code or cur.code
        err = ""
        for c in reversed(bank):
            if c.code == prev:
                err = "\n".join(c.obs) if c.obs else ""
                break
        if not err:
            ok, report = check_candidate(prev, problem)
            err = report.strip() or "produced wrong output"
        prompt = RETRY_TMPL.format(entry=entry, prompt=problem["prompt"], tests=tests,
                                   code=prev, obs=err, err="")
        messages = [{"role": "user", "content": base},
                    {"role": "assistant", "content": last_reply or ("```python\n" + prev + "\n```")},
                    {"role": "user", "content": prompt}]
        reply = call_llm(llm, messages, min(0.6, 0.2 * calls))
        calls += 1
        code = strip_tests(extract_code(reply))
        if not looks_like_code(code) or not defines_entry(code, entry):
            if not fallback and code.strip():
                fallback = code
            last_reply = ""
            continue
        note(code, calls)
        last_reply, last_code = reply, code
        if bank[-1].ok:
            return bank[-1].code

    if bank:
        return max(bank, key=Cand.rank).code
    if fallback:
        return fallback
    return f"def {entry}(*args, **kwargs):\n    return None\n"
