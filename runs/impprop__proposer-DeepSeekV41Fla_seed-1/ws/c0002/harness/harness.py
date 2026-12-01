"""Harness: multi-candidate generation + example-test verification + differential selection.

Contract (do not change the signature):
    solve(problem: dict, llm) -> str
        problem: {"task_id", "prompt", "entry_point", "example_tests", "imports"}
        llm(messages, temperature=None, max_tokens=None) -> str   # the frozen backbone
    Return the full Python source of a solution that defines problem["entry_point"].

Strategy
--------
1. Ask the backbone for several independent candidate solutions using different
   prompt framings and temperatures, so we get *diversity* instead of one sample.
2. Hard-filter candidates by actually executing the provided example tests in a
   subprocess (compile errors, crashes and wrong answers are dropped).
3. Among the survivors, run *differential testing*: derive mutated inputs from
   the example calls, execute every candidate on them, and keep the candidate
   that agrees most with the others (a medoid / majority vote).  This repairs
   solutions that match the single example but are wrong on edge cases
   (negatives, zeros, duplicates, empty input, ...) which the example never
   exercises.
4. If nothing survives, spend one call asking the backbone to repair its own
   output given the real traceback.

Only the Python standard library is used.
"""
import ast
import json
import os
import random
import re
import subprocess
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
with open(os.path.join(HERE, "prompt.md")) as _f:
    PROMPT = _f.read()

MAX_CALLS = 6
RUN_TIMEOUT = 8.0
N_CANDIDATES = 3
DEADLINE_S = 68.0

VARIANTS = [
    "",
    "Before writing the code, think through the edge cases (empty input, zeros, "
    "negative numbers, duplicates, a single element, unsorted input) and make "
    "sure your implementation handles all of them.",
    "Use a simple, obviously-correct approach. Prefer built-in functions and small "
    "expressions where they make correctness obvious rather than clever tricks.",
    "Careful: the single example below is only a smoke test. Your function must be "
    "correct in general, especially for negative numbers, zeros, empty inputs, "
    "duplicates and unsorted inputs.",
]


# --------------------------------------------------------------------------- #
# code extraction
# --------------------------------------------------------------------------- #
def _blocks(text):
    return re.findall(r"```(?:python|py)?[ \t]*\r?\n(.*?)```", text, flags=re.S)


def _trim_to_code(text):
    """Drop leading prose before the first plausible code line."""
    lines = text.splitlines()
    for i, line in enumerate(lines):
        if re.match(r"^\s*(import|from|def|class)\s", line) or re.match(r"^\s*#", line):
            return "\n".join(lines[i:])
    return text


def _compiles(src):
    try:
        compile(src, "<candidate>", "exec")
        return True
    except BaseException:
        return False


def _repair_syntax(src):
    """Drop trailing junk lines until the source compiles."""
    if _compiles(src):
        return src
    lines = src.splitlines()
    while len(lines) > 1:
        lines.pop()
        while lines and not lines[-1].strip():
            lines.pop()
        cand = "\n".join(lines)
        if cand.strip() and _compiles(cand):
            return cand
    return src


def extract_candidates(text, entry_point=None):
    """Return a ranked list of plausible code candidates from a model reply."""
    if not text or not text.strip():
        return []
    text = text.strip()
    cands = [b.strip() for b in _blocks(text) if b.strip()]
    if not cands:
        cands = [_trim_to_code(text).strip()]

    if entry_point:
        pat = re.compile(
            r"^\s*(?:async\s+)?def\s+" + re.escape(entry_point) + r"\s*\(", re.M
        )
        with_def = [c for c in cands if pat.search(c)]
        if with_def:
            cands = with_def

    # normalise each, keeping order but de-duplicating
    out = []
    seen = set()
    for c in cands:
        c = _repair_syntax(c)
        if not c.strip() or c in seen:
            continue
        seen.add(c)
        out.append(c)
    return out


def extract_code(text, entry_point=None):
    cands = extract_candidates(text, entry_point)
    return cands[0] if cands else ""


# --------------------------------------------------------------------------- #
# subprocess helpers
# --------------------------------------------------------------------------- #
def _run_source(source, timeout=RUN_TIMEOUT):
    path = None
    try:
        fd, path = tempfile.mkstemp(suffix=".py")
        with os.fdopen(fd, "w") as f:
            f.write(source)
        p = subprocess.run(
            [sys.executable, "-I", "-S", "-B", path],
            capture_output=True,
            text=True,
            timeout=timeout,
        )
        return p.returncode, ((p.stderr or "") + (p.stdout or ""))
    except subprocess.TimeoutExpired:
        return -1, "timeout"
    except BaseException as e:  # pragma: no cover
        return -2, "%s: %s" % (type(e).__name__, e)
    finally:
        if path and os.path.exists(path):
            try:
                os.unlink(path)
            except OSError:
                pass


def check_examples(code, problem):
    """Return (ok, detail) by executing the provided example tests."""
    tests = "\n".join(problem.get("example_tests") or [])
    if not tests.strip():
        return True, ""
    rc, out = _run_source(code + "\n\n" + tests + "\n")
    return rc == 0, out[-600:]


# --------------------------------------------------------------------------- #
# differential testing
# --------------------------------------------------------------------------- #
_RUNNER = r'''
import copy, json
CODE = %s
ENTRY = %s
INPUTS = %s
OUT = %s

def canon(v, depth=0):
    if depth > 6:
        return "..."
    if isinstance(v, bool) or v is None:
        return repr(v)
    if isinstance(v, float):
        if v != v:
            return "nan"
        return repr(round(v, 9))
    if isinstance(v, int):
        return repr(v)
    if isinstance(v, str):
        return repr(v)
    if isinstance(v, (set, frozenset)):
        return "{" + ",".join(sorted(canon(x, depth + 1) for x in v)) + "}"
    if isinstance(v, dict):
        return "{" + ",".join(
            canon(k, depth + 1) + ":" + canon(x, depth + 1)
            for k, x in sorted(v.items(), key=lambda kv: repr(kv[0]))
        ) + "}"
    if isinstance(v, (list, tuple)):
        return type(v).__name__ + "[" + ",".join(canon(x, depth + 1) for x in v) + "]"
    return type(v).__name__ + ":" + repr(v)[:100]

res = []
try:
    ns = {"__name__": "candidate"}
    exec(compile(CODE, "<candidate>", "exec"), ns)
except BaseException as e:
    res = ["LOADERR:" + type(e).__name__] * len(INPUTS)
else:
    fn = ns.get(ENTRY)
    if not callable(fn):
        res = ["NOFN"] * len(INPUTS)
    else:
        for args in INPUTS:
            try:
                r = fn(*copy.deepcopy(args))
                res.append("OK:" + canon(r)[:300])
            except BaseException as e:
                res.append("EXC:" + type(e).__name__)
with open(OUT, "w") as f:
    json.dump(res, f)
'''


def _is_simple(v):
    if isinstance(v, (bool, int, float, str)) or v is None:
        return True
    if isinstance(v, (list, tuple)):
        return all(_is_simple(x) for x in v)
    return False


def _example_args(problem):
    entry = problem.get("entry_point") or ""
    sets = []
    for t in problem.get("example_tests") or []:
        try:
            tree = ast.parse(t)
        except SyntaxError:
            continue
        for node in ast.walk(tree):
            if not isinstance(node, ast.Call):
                continue
            fname = getattr(node.func, "id", None) or getattr(node.func, "attr", None)
            if fname != entry:
                continue
            try:
                vals = [ast.literal_eval(a) for a in node.args]
            except Exception:
                continue
            if vals and all(_is_simple(v) for v in vals):
                sets.append(vals)
    return sets


def _mutate(v, rng):
    if isinstance(v, bool):
        return rng.choice([True, False])
    if isinstance(v, int):
        return rng.choice([0, 1, 2, 3, 4, 5, 6, 7, 10, -1, -2, -3, -5])
    if isinstance(v, float):
        return rng.choice([0.0, 1.0, -1.5, 2.5, 10.0, -3.0])
    if isinstance(v, str):
        alphabet = "abcxyzABC 0123._-"
        n = rng.randint(0, 7)
        return "".join(rng.choice(alphabet) for _ in range(n))
    if isinstance(v, (list, tuple)):
        n = rng.randint(0, 6)
        pool = list(v)
        elems = []
        for _ in range(n):
            if pool and rng.random() < 0.85:
                elems.append(_mutate(rng.choice(pool), rng))
            else:
                elems.append(rng.choice([0, 1, 2, 3, -1]))
        return elems if isinstance(v, list) else tuple(elems)
    return v


def _gen_inputs(problem, n=16):
    sets = _example_args(problem)
    if not sets:
        return []
    rng = random.Random(20240617)
    out = []
    for _ in range(n):
        base = rng.choice(sets)
        out.append([_mutate(v, rng) for v in base])
    return out


def _run_inputs(code, entry, inputs):
    fd, outp = tempfile.mkstemp(suffix=".json")
    os.close(fd)
    src = _RUNNER % (repr(code), repr(entry), repr(inputs), repr(outp))
    try:
        rc, _ = _run_source(src)
        if rc != 0:
            return None
        with open(outp) as f:
            res = json.load(f)
        if not isinstance(res, list) or len(res) != len(inputs):
            return None
        return res
    except BaseException:
        return None
    finally:
        try:
            os.unlink(outp)
        except OSError:
            pass


_BAD = ("EXC:", "LOADERR:", "NOFN")


def _select_best(candidates, problem):
    """Medoid selection over differential test results."""
    if len(candidates) == 1:
        return candidates[0]
    inputs = _gen_inputs(problem)
    if not inputs:
        return candidates[0]
    entry = problem.get("entry_point") or ""
    results = [_run_inputs(c, entry, inputs) for c in candidates]

    live = [i for i in range(len(candidates)) if results[i] is not None]
    if not live:
        return candidates[0]
    if len(live) == 1:
        return candidates[live[0]]

    m = len(inputs)
    # discard inputs on which most candidates blow up (probably invalid inputs)
    keep = [k for k in range(m)
            if sum(1 for i in live if results[i][k].startswith(_BAD)) * 2 <= len(live)]
    if len(keep) < 3:
        keep = list(range(m))

    best_i, best_s = live[0], None
    for i in live:
        s = 0.0
        for j in live:
            if i == j:
                continue
            agree = sum(1 for k in keep if results[i][k] == results[j][k])
            s += agree / float(len(keep))
        exc = sum(1 for k in keep if results[i][k].startswith(_BAD)) / float(len(keep))
        s -= 0.25 * exc
        s -= 1e-4 * i  # tie-break toward earlier (default-temperature) candidates
        if best_s is None or s > best_s:
            best_s, best_i = s, i
    return candidates[best_i]


# --------------------------------------------------------------------------- #
# llm helpers
# --------------------------------------------------------------------------- #
def _call(llm, messages, temperature=None, max_tokens=None):
    try:
        return llm(messages, temperature=temperature, max_tokens=max_tokens) or ""
    except TypeError:
        pass
    except BaseException:
        pass
    try:
        return llm(messages) or ""
    except BaseException:
        return ""


def _build_user(problem, variant_idx):
    imports = problem.get("imports") or []
    imp_txt = ("You may use these modules: " + ", ".join(imports)) if imports else \
        "Standard library only; no extra imports are required."
    user = (
        PROMPT.replace("{{PROMPT}}", str(problem.get("prompt", "")))
        .replace("{{ENTRY_POINT}}", str(problem.get("entry_point", "")))
        .replace("{{EXAMPLES}}", "\n".join(problem.get("example_tests") or []))
        .replace("{{IMPORTS}}", imp_txt)
    )
    extra = VARIANTS[variant_idx % len(VARIANTS)]
    if extra:
        user = user + "\n\n" + extra
    return user


# --------------------------------------------------------------------------- #
# entry point
# --------------------------------------------------------------------------- #
def solve(problem: dict, llm) -> str:
    t0 = time.time()
    entry = problem.get("entry_point") or ""
    temps = [None, 0.3, 0.7, 1.0]

    raw = []
    calls = 0
    for i in range(N_CANDIDATES):
        if calls >= MAX_CALLS or (time.time() - t0) > DEADLINE_S:
            break
        msg = _build_user(problem, i)
        reply = _call(llm, [{"role": "user", "content": msg}],
                      temperature=temps[i % len(temps)])
        calls += 1
        for code in extract_candidates(reply, entry):
            if code not in raw:
                raw.append(code)

    if not raw:
        return ""

    # hard filter on the provided example tests
    verified = []
    first_err = ""
    for code in raw:
        ok, detail = check_examples(code, problem)
        if ok:
            if code not in verified:
                verified.append(code)
        elif not first_err:
            first_err = detail

    # nothing works: one repair attempt on the most promising candidate
    if not verified and calls < MAX_CALLS and (time.time() - t0) < DEADLINE_S:
        base = raw[0]
        repair_msg = (
            _build_user(problem, 0)
            + "\n\nYour previous attempt was:\n\n```python\n"
            + base
            + "\n```\n\nExecuting it against the example test produced this error:\n\n```\n"
            + (first_err or "unknown failure")[-800:]
            + "\n```\n\nFix the bug and reply with the complete corrected solution in a "
            "single ```python code block."
        )
        reply = _call(llm, [{"role": "user", "content": repair_msg}], temperature=0.0)
        calls += 1
        for fixed in extract_candidates(reply, entry):
            ok, _ = check_examples(fixed, problem)
            if ok:
                if fixed not in verified:
                    verified.append(fixed)
            elif fixed not in raw:
                raw.append(fixed)

    if not verified:
        # the example test may itself be unsatisfiable; fall back to the first
        # syntactically valid candidate.
        for code in raw:
            if _compiles(code):
                return code
        return raw[0]

    try:
        best = _select_best(verified, problem)
    except BaseException:
        best = verified[0]

    # ---- self-critique stage -------------------------------------------- #
    # Sampling alone cannot fix *correlated* errors: every sample can share the
    # same conceptual bug, in which case majority voting has nothing to vote
    # against.  Ask the backbone to audit its own solution against an explicit
    # edge-case checklist and to emit a corrected version only if it finds a
    # real defect.  A "no bug" answer leaves the verified solution untouched,
    # so tasks that already pass are not disturbed.
    if calls < MAX_CALLS and (time.time() - t0) < DEADLINE_S:
        try:
            revised = _critique(llm, problem, best)
        except BaseException:
            revised = ""
        if revised and revised.strip() != best.strip():
            ok, _ = check_examples(revised, problem)
            if ok:
                best = revised

    return best


def _critique(llm, problem, code):
    """Ask the backbone to audit `code`; return a corrected version or ''."""
    entry = problem.get("entry_point") or ""
    msg = (
        "You are reviewing a Python solution for this task:\n\n"
        + str(problem.get("prompt", ""))
        + "\n\nThe function must be named `" + entry + "`.\n\n"
        "Proposed solution:\n\n```python\n" + code + "\n```\n\n"
        "Audit it carefully. Work through these checks explicitly:\n"
        "1. Empty / minimal input (empty list, empty string, n = 0 or 1).\n"
        "2. Negative numbers and zeros (sign handling, products, sums).\n"
        "3. Duplicates and repeated values.\n"
        "4. Unsorted input, when the task does not promise sorted data.\n"
        "5. Whether the returned *type* matches the task (list vs tuple vs str).\n"
        "6. Off-by-one errors in loops and slices.\n\n"
        "If the solution is fully correct, reply with exactly the token NO_BUG "
        "and nothing else.\n"
        "Otherwise reply with the complete corrected solution in a single "
        "```python code block (no commentary)."
    )
    reply = _call(llm, [{"role": "user", "content": msg}], temperature=0.0)
    if not reply:
        return ""
    if "NO_BUG" in reply and not _blocks(reply):
        return ""
    cands = extract_candidates(reply, entry)
    return cands[0] if cands else ""

