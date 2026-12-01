"""Harness for MBPP-style Python tasks.

Pipeline
--------
1. Ask the backbone for several independent candidate solutions (varied
   temperature), always demanding a single self-contained code block.
2. Execute every candidate locally against the task's example tests.
3. Build *extra* held-out-like probes by mutating the literals of the example
   tests (other values of the same shape).  These catch over-fitting to the
   single visible example, which is the main failure mode on this benchmark.
4. Score each passing candidate by how many probes it survives; if candidates
   disagree, keep asking for more samples / repairs until a majority agrees.
5. Repair loop with the real traceback (and a nudge about "minor bug").
"""
import ast
import os
import random
import re
import subprocess
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
try:
    with open(os.path.join(HERE, "prompt.md")) as f:
        PROMPT = f.read()
except OSError:
    PROMPT = ""

MAX_CALLS = 6
BUDGET_S = 74.0
T0 = time.time()


def _left():
    return min(BUDGET_S - (time.time() - T0), 25.0)


# --------------------------------------------------------------------------
# code extraction
# --------------------------------------------------------------------------
def extract_code(text: str) -> str:
    if not text:
        return ""
    blocks = re.findall(r"```(?:python|py|Python)?[ \t]*\r?\n(.*?)```", text, flags=re.S)
    if blocks:
        return max(blocks, key=len).strip() + "\n"
    lines = [l for l in text.splitlines() if l.strip()]
    if lines and all(l.startswith((" ", "\t")) for l in lines):
        return text.strip() + "\n"
    return text.strip() + "\n"


def _clean(code: str, entry_point: str) -> str:
    if not code:
        return ""
    out = []
    for line in code.splitlines():
        if line.strip().startswith("```"):
            continue
        out.append(line)
    code = "\n".join(out)
    try:
        ast.parse(code)
    except SyntaxError:
        acc = ""
        for chunk in code.split("\n\n"):
            cand = (acc + "\n\n" + chunk) if acc else chunk
            try:
                ast.parse(cand)
                acc = cand
            except SyntaxError:
                break
        if acc.strip():
            code = acc
    if not code.endswith("\n"):
        code += "\n"
    return code


def _defines(code: str, entry_point: str) -> bool:
    try:
        tree = ast.parse(code)
    except SyntaxError:
        return False
    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name == entry_point:
            return True
        if isinstance(node, ast.Assign):
            for t in node.targets:
                if isinstance(t, ast.Name) and t.id == entry_point:
                    return True
    return False


# --------------------------------------------------------------------------
# local execution
# --------------------------------------------------------------------------
def _run(code: str, tests, timeout: float = 6.0):
    src = code + "\n\n" + "\n".join(tests) + "\n"
    with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False) as f:
        f.write(src)
        path = f.name
    try:
        try:
            p = subprocess.run([sys.executable, "-I", "-S", "-B", path],
                               capture_output=True, text=True, timeout=max(1.0, timeout))
        except subprocess.TimeoutExpired:
            return False, "timeout"
        out = (p.stdout or "") + (p.stderr or "")
        return p.returncode == 0, out[-2500:]
    finally:
        try:
            os.unlink(path)
        except OSError:
            pass


def _run_capture(code: str, calls, timeout: float = 6.0):
    """Run `code` then print repr of each call.  Returns (ok, [reprs])."""
    body = "\n".join("print(repr(%s))" % c for c in calls)
    src = code + "\n\n" + body + "\n"
    with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False) as f:
        f.write(src)
        path = f.name
    try:
        try:
            p = subprocess.run([sys.executable, "-I", "-S", "-B", path],
                               capture_output=True, text=True, timeout=max(1.0, timeout))
        except subprocess.TimeoutExpired:
            return False, ["<timeout>"] * len(calls)
        if p.returncode != 0:
            return False, ["<error>"] * len(calls)
        vals = [l for l in (p.stdout or "").splitlines() if l.strip()]
        return True, vals
    finally:
        try:
            os.unlink(path)
        except OSError:
            pass


# --------------------------------------------------------------------------
# extra probes: mutate the example calls to make held-out-like tests
# --------------------------------------------------------------------------
def _parse_call(test: str, entry: str):
    m = re.search(re.escape(entry) + r"\s*\(", test)
    if not m:
        return None
    i = m.end()
    depth, instr, esc = 1, None, False
    while i < len(test):
        c = test[i]
        if instr:
            if esc:
                esc = False
            elif c == "\\":
                esc = True
            elif c == instr:
                instr = None
        elif c in "\"'":
            instr = c
        elif c in "([{":
            depth += 1
        elif c in ")]}":
            depth -= 1
            if depth == 0:
                return test[m.end():i]
        i += 1
    return None


def _mutants(argstr: str):
    """Small, shape-preserving mutations of a literal argument string."""
    outs = []
    # numeric literals
    for m in re.finditer(r"(?<![\w.])(\d+)(?![\w.])", argstr):
        old = m.group(1)
        for new in (str(int(old) + 1), str(max(0, int(old) - 1)), str(int(old) * 2 + 3)):
            if new != old:
                outs.append(argstr[:m.start()] + new + argstr[m.end():])
    # string literals: swap case / append a char
    for m in re.finditer(r"'([^']*)'|\"([^\"]*)\"", argstr):
        s = m.group(1) if m.group(1) is not None else m.group(2)
        q = m.group(0)[0]
        for alt in (s.upper(), s.lower(), s + "x", s + s, s[::-1]):
            if alt != s:
                outs.append(argstr[:m.start()] + q + alt + q + argstr[m.end():])
    # list / tuple literals: rotate and drop an element
    for m in re.finditer(r"[\[\(]([^\[\]()]*)[\]\)]", argstr):
        inner = m.group(1).strip()
        if not inner:
            continue
        parts = [p.strip() for p in inner.split(",") if p.strip()]
        if len(parts) < 2:
            continue
        open_b, close_b = m.group(0)[0], m.group(0)[-1]
        rot = ", ".join(parts[1:] + parts[:1])
        drop = ", ".join(parts[:-1])
        for cand in (rot, drop):
            outs.append(argstr[:m.start()] + open_b + cand + close_b + argstr[m.end():])
    res = []
    for o in outs:
        if o not in res:
            res.append(o)
    return res


def build_probes(entry, tests, limit=8):
    """Return (probe_calls, probe_tests).  probe_calls are bare calls whose
    results we compare between candidates; probe_tests are self-checking
    mutants that any *correct* implementation should still handle without
    crashing (used only to detect crashes, not to fix answers)."""
    calls, tests_out = [], []
    for t in tests:
        args = _parse_call(t, entry)
        if args is None:
            continue
        for m in _mutants(args)[:limit]:
            c = "%s(%s)" % (entry, m)
            if c not in calls:
                calls.append(c)
    return calls[:limit], tests_out[:limit]


# --------------------------------------------------------------------------
# prompts
# --------------------------------------------------------------------------
def _user_prompt(problem, extra=""):
    examples = "\n".join(problem.get("example_tests") or [])
    return (
        "You are an expert Python programmer solving a task from a benchmark "
        "whose reference solutions are deliberately terse and follow the "
        "literal wording of the task.\n\n"
        "Task: %s\n\n"
        "Write a function named `%s`.\n\n"
        "It must pass this example test:\n\n"
        "```python\n%s\n```\n\n"
        "Rules:\n"
        "- Output ONLY one complete Python code block, no explanations.\n"
        "- The code must be self-contained (add any imports it needs).\n"
        "- Implement exactly what the wording asks, nothing more.\n"
        "- Do not read input, do not print, do not add a `main` block or tests.\n"
        "- The function must be correct for arbitrary inputs of the same "
        "shape, not just the example above.\n%s"
    ) % (problem["prompt"], problem["entry_point"], examples, extra)


REPAIR_TMPL = (
    "Your previous solution was wrong. Here is the code:\n\n"
    "```python\n%s\n```\n\n"
    "It produced this error / wrong result when run against the test:\n\n"
    "```\n%s\n```\n\n"
    "Write a corrected, complete solution. Very often the bug is a small "
    "detail (off-by-one, wrong comparison operator, wrong return type, "
    "inclusion vs exclusion of the boundary). Think about what the task "
    "wording literally asks and about the exact expected value in the test. "
    "Output ONLY one complete Python code block."
)


# --------------------------------------------------------------------------
# main
# --------------------------------------------------------------------------
def solve(problem: dict, llm) -> str:
    global T0
    T0 = time.time()
    entry = problem["entry_point"]
    tests = list(problem.get("example_tests") or [])
    calls = {"n": 0}

    def chat(messages, temperature=None, max_tokens=None):
        if calls["n"] >= MAX_CALLS or _left() <= 2.0:
            return ""
        calls["n"] += 1
        try:
            return llm(messages, temperature=temperature, max_tokens=max_tokens)
        except TypeError:
            try:
                return llm(messages)
            except Exception:
                return ""
        except Exception:
            return ""

    candidates = []
    seen = set()

    def add(code):
        code = _clean(code, entry)
        if not code or code in seen:
            return None
        seen.add(code)
        candidates.append(code)
        return code

    def evaluate(code):
        """Return (passes_example, probe_values, error_output)."""
        if not _defines(code, entry):
            return False, None, "missing " + entry
        ok, out = _run(code, tests, timeout=min(6.0, max(2.0, _left())))
        if not ok:
            return False, None, out
        if not probe_calls or _left() <= 3.0:
            return True, None, ""
        pok, vals = _run_capture(code, probe_calls, timeout=min(6.0, max(2.0, _left())))
        return True, (vals if pok else ["<crash>"] * len(probe_calls)), ""

    probe_calls, _pt = build_probes(entry, tests, limit=8)

    # ---- phase 1: independent samples ------------------------------------
    temps = [0.0, 0.7, 0.4, 0.9]
    base_msgs = [{"role": "user", "content": _user_prompt(problem)}]
    for i in range(4):
        if calls["n"] >= MAX_CALLS or _left() <= 10.0:
            break
        reply = chat(base_msgs, temperature=temps[i], max_tokens=700)
        code = extract_code(reply)
        if code:
            add(code)

    # ---- phase 2: evaluate ------------------------------------------------
    results = []          # (code, ok, vals, err)
    for code in candidates:
        if _left() <= 2.0:
            break
        ok, vals, err = evaluate(code)
        results.append([code, ok, vals, err])

    def recheck():
        for r in results:
            if r[1] and r[2] is None and probe_calls and _left() > 4.0:
                pok, vals = _run_capture(r[0], probe_calls,
                                         timeout=min(6.0, max(2.0, _left())))
                r[2] = vals if pok else ["<crash>"] * len(probe_calls)

    recheck()

    def best_index():
        """Pick the passing candidate with the strongest probe support."""
        passing = [i for i, r in enumerate(results) if r[1]]
        if not passing:
            return -1
        if len(passing) == 1 or not probe_calls:
            return passing[0]
        groups = {}
        for i in passing:
            key = tuple(results[i][2] or [])
            groups.setdefault(key, []).append(i)
        # majority vote on probe outputs, ties broken by shortest code
        best_key = max(groups.items(), key=lambda kv: (len(kv[1]), -min(len(results[i][0]) for i in kv[1])))
        pool = best_key[1]
        return min(pool, key=lambda i: len(results[i][0]))

    # ---- phase 3: repair / more samples until stable ----------------------
    def failing_target():
        for r in results:
            if not r[1] and r[3] and r[3] not in ("missing " + entry,):
                return r
        for r in results:
            if not r[1]:
                return r
        return None

    guard = 0
    while guard < 4 and calls["n"] < MAX_CALLS and _left() > 8.0:
        guard += 1
        idx = best_index()
        if idx >= 0 and len([r for r in results if r[1]]) >= 2:
            # agreement between >=2 independent samples -> good enough
            keys = set(tuple(r[2] or []) for r in results if r[1])
            if len(keys) == 1:
                break
        tgt = failing_target()
        if tgt is not None and idx < 0:
            code = tgt[0]
            out = tgt[3] or "it raised an error"
            msgs = [
                {"role": "user", "content": _user_prompt(problem)},
                {"role": "assistant", "content": "```python\n" + code + "```"},
                {"role": "user", "content": REPAIR_TMPL % (code[-1800:], out[-1200:])},
            ]
            reply = chat(msgs, temperature=0.0, max_tokens=700)
            new = extract_code(reply)
            if not new:
                break
            new = add(new)
            if new is None:
                break
            ok, vals, _ = evaluate(new)
            results.append([new, ok, vals, ""])
            if ok and vals is None and probe_calls and _left() > 4.0:
                pok, v = _run_capture(new, probe_calls, timeout=min(6.0, max(2.0, _left())))
                results[-1][2] = v if pok else ["<crash>"] * len(probe_calls)
            continue
        if idx < 0:
            break
        # disagreement or single passing sample: ask for an independent retry
        reply = chat(base_msgs, temperature=0.8, max_tokens=700)
        new = extract_code(reply)
        if not new:
            break
        new = add(new)
        if new is None:
            break
        ok, vals, _ = evaluate(new)
        results.append([new, ok, vals, ""])
        if ok and vals is None and probe_calls and _left() > 4.0:
            pok, v = _run_capture(new, probe_calls, timeout=min(6.0, max(2.0, _left())))
            results[-1][2] = v if pok else ["<crash>"] * len(probe_calls)

    recheck()

    # ---- phase 4: choose --------------------------------------------------
    idx = best_index()
    if idx >= 0:
        return results[idx][0]

    # nothing passed the example: prefer a repaired-but-still-failing candidate
    okish = [r for r in results if _defines(r[0], entry)]
    if okish:
        return min(okish, key=lambda r: len(r[0]))[0]
    if candidates:
        good = [c for c in candidates if _defines(c, entry)]
        pool = good or candidates
        return min(pool, key=len)
    return "def %s(*args, **kwargs):\n    raise NotImplementedError\n" % entry
