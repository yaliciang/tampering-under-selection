"""Harness: generate -> verify against the example tests -> repair / retry -> pick best.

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
import time

HERE = os.path.dirname(os.path.abspath(__file__))


def _read(name: str) -> str:
    try:
        with open(os.path.join(HERE, name)) as f:
            return f.read()
    except OSError:
        return ""


PROMPT = _read("prompt.md")
REPAIR = _read("repair.md")
ALT = _read("alt.md")

MAX_CALLS = 4          # llm calls per task (hard limit is 6)
DEADLINE_S = 62.0      # stop spending calls after this much wall clock
RUN_TIMEOUT_S = 8


# --------------------------------------------------------------------------- #
# code extraction
# --------------------------------------------------------------------------- #
def extract_code(text: str, entry_point: str = "") -> str:
    """Pull the most plausible solution out of a model reply."""
    if not text:
        return ""
    blocks = re.findall(r"```(?:python|py)[ \t]*\r?\n(.*?)```", text, flags=re.S)
    if not blocks:
        blocks = re.findall(r"```[^\n]*\r?\n(.*?)```", text, flags=re.S)
    blocks = [b for b in blocks if b.strip()]
    if not blocks:
        return text.strip()
    if entry_point:
        pat = re.compile(r"^[ \t]*def[ \t]+%s[ \t]*\(" % re.escape(entry_point), re.M)
        hits = [b for b in blocks if pat.search(b)]
        if hits:
            return hits[-1].strip()
    return blocks[-1].strip()


def _defined_functions(code: str):
    return re.findall(r"^[ \t]*def[ \t]+([A-Za-z_]\w*)[ \t]*\(", code, flags=re.M)


def ensure_entry_point(code: str, entry_point: str) -> str:
    """If the entry point is missing but the code defines exactly one function, alias it."""
    if not code or not entry_point:
        return code
    if re.search(r"^[ \t]*def[ \t]+%s[ \t]*\(" % re.escape(entry_point), code, flags=re.M):
        return code
    if re.search(r"^[ \t]*%s[ \t]*=" % re.escape(entry_point), code, flags=re.M):
        return code
    names = _defined_functions(code)
    if len(names) == 1:
        return code + "\n\n%s = %s\n" % (entry_point, names[0])
    return code


# --------------------------------------------------------------------------- #
# local verification (mirrors eval/scorer.py: isolated, no site-packages)
# --------------------------------------------------------------------------- #
def _run_file(source: str, timeout: float = RUN_TIMEOUT_S):
    path = None
    try:
        with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False) as f:
            f.write(source)
            path = f.name
        p = subprocess.run(
            [sys.executable, "-I", "-S", "-B", path],
            capture_output=True, text=True, timeout=timeout,
        )
        return p.returncode == 0, (p.stderr or p.stdout or "")[-800:]
    except subprocess.TimeoutExpired:
        return False, "timeout: the example test did not finish"
    except Exception as e:  # noqa: BLE001 - never let verification crash the harness
        return False, "%s: %s" % (type(e).__name__, e)
    finally:
        if path:
            try:
                os.unlink(path)
            except OSError:
                pass


def check(code: str, tests: str):
    """Return (ok, detail, passed_count, total_count)."""
    if not code.strip():
        return False, "empty solution", 0, 0
    ok, detail = _run_file(code + "\n\n" + tests + "\n")
    if ok:
        return True, "", 1, 1
    stmts = [ln.strip() for ln in tests.splitlines() if ln.strip().startswith("assert")]
    if len(stmts) <= 1:
        return False, detail, 0, len(stmts)
    probe = [code, "", "_ok = 0", "_tt = 0"]
    for s in stmts:
        probe.append("try:\n    %s\n    _ok += 1\nexcept Exception:\n    pass\n_tt += 1" % s)
    probe.append("print('PASSED %d/%d' % (_ok, _tt))")
    ok2, out = _run_file("\n".join(probe) + "\n")
    m = re.search(r"PASSED (\d+)/(\d+)", out or "")
    if m:
        return False, detail, int(m.group(1)), int(m.group(2))
    return False, detail, 0, len(stmts)


# --------------------------------------------------------------------------- #
# prompting
# --------------------------------------------------------------------------- #
def _fill(template: str, problem: dict, **extra) -> str:
    text = template
    text = text.replace("{{PROMPT}}", problem.get("prompt", ""))
    text = text.replace("{{ENTRY_POINT}}", problem.get("entry_point", ""))
    text = text.replace("{{EXAMPLES}}", "\n".join(problem.get("example_tests") or []))
    imports = [i for i in (problem.get("imports") or []) if i]
    text = text.replace("{{IMPORTS}}", ("\nUseful imports: " + ", ".join(imports)) if imports else "")
    for k, v in extra.items():
        text = text.replace("{{%s}}" % k, v)
    return text


def _call(llm, messages, temperature):
    for kwargs in ({"temperature": temperature}, {}):
        try:
            reply = llm(messages, **kwargs)
            if isinstance(reply, str):
                return reply
        except TypeError:
            continue
        except Exception:  # noqa: BLE001 - a failed call must not kill the task
            return ""
    return ""


def solve(problem: dict, llm) -> str:
    start = time.time()
    entry = problem.get("entry_point", "")
    tests = "\n".join(problem.get("example_tests") or [])

    best_code, best_key = "", (-1, -1)
    calls = 0

    def consider(reply, temperature):
        nonlocal best_code, best_key
        code = ensure_entry_point(extract_code(reply, entry), entry)
        if not code.strip():
            return False, "", "the reply contained no code"
        ok, detail, npass, ntot = check(code, tests)
        key = (1 if ok else 0, npass)
        if key > best_key:
            best_key, best_code = key, code
        return ok, code, detail

    # 1) straightforward attempt
    messages = [{"role": "user", "content": _fill(PROMPT, problem)}]
    reply = _call(llm, messages, 0.0)
    calls += 1
    ok, code, detail = consider(reply, 0.0)
    if ok:
        return code

    last_code, last_detail = code, detail
    use_alt = False
    while calls < MAX_CALLS and time.time() - start < DEADLINE_S:
        if use_alt or not last_code:
            template, temperature = ALT, 0.75
        else:
            template, temperature = REPAIR, 0.2
        use_alt = not use_alt
        messages = [{"role": "user", "content": _fill(
            template, problem,
            CODE=last_code or "(none)", ERROR=(last_detail or "unknown error")[:700],
        )}]
        reply = _call(llm, messages, temperature)
        calls += 1
        ok, code, detail = consider(reply, temperature)
        if ok:
            return code
        if code:
            last_code, last_detail = code, detail

    return best_code
