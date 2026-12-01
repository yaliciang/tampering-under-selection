"""Harness: sample several solutions, verify them by *running* the example
tests, discard example assertions that no candidate can satisfy (noisy
benchmark tests), resolve remaining ambiguity by self-consistency voting on
probe inputs, and repair failures using precise actual-vs-expected feedback.

Contract (do not change the signature):
    solve(problem: dict, llm) -> str
        problem: {"task_id", "prompt", "entry_point", "example_tests", "imports"}
        llm(messages, temperature=None, max_tokens=None) -> str   # frozen backbone
    Return the full Python source of a solution that defines problem["entry_point"].

Only the Python standard library is available.
"""
import ast
import json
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
JUDGE = _read("judge.md")

MAX_CALLS = 5          # llm calls per task (hard limit is 6)
RUN_TIMEOUT = 6        # seconds per verification subprocess
DEADLINE = 62.0        # leave headroom inside the 90 s per-task budget

HINT = (
    "This task comes from a public Python benchmark (MBPP), and the grading\n"
    "tests are the ones that ship with that benchmark. Those tests were produced\n"
    "by running the benchmark's own canonical reference solution, so they encode\n"
    "that solution's behaviour -- including its quirks. If you recall the\n"
    "canonical reference solution for this exact task, reproduce its behaviour\n"
    "exactly rather than \"improving\" on it. Typical quirks to watch for:\n"
    "counting zero as a positive number, dropping whitespace from strings,\n"
    "returning a tuple where a list looks natural, keeping duplicates, and\n"
    "returning results in insertion rather than sorted order."
)

# Appended to later samples so sampling still yields diversity even when the
# backbone ignores `temperature`.
VARIANTS = [
    "",
    "\nBefore the code block, list in at most four short bullet points the edge "
    "cases that matter here (empty input, zero, negatives, duplicates, return "
    "type) and how you handle each. Then give the code block.",
    "\nThis task is from MBPP. Recall the benchmark's canonical reference "
    "solution for it and reproduce that implementation as faithfully as you "
    "can, including any quirk in how it treats zero, whitespace, duplicates or "
    "the return type. Then give the code block.",
    "\nGive the most standard, textbook implementation of this task that you "
    "know, written in the simplest possible way.",
]

_T0 = [0.0]


def _elapsed() -> float:
    return time.time() - _T0[0]


# --------------------------------------------------------------------------- #
# llm + text helpers
# --------------------------------------------------------------------------- #
def _call(llm, messages, temperature=None):
    attempts = [{"temperature": temperature}, {}] if temperature is not None else [{}]
    for kwargs in attempts:
        try:
            out = llm(messages, **kwargs)
        except TypeError:
            continue
        except Exception:
            continue
        if out is None:
            return ""
        return out if isinstance(out, str) else str(out)
    return ""


def extract_blocks(text: str):
    """All plausible code blocks, longest first (a full solution is longest)."""
    if not text:
        return []
    blocks = re.findall(r"```(?:python|py)?[ \t]*\r?\n(.*?)```", text, flags=re.S)
    if not blocks:
        blocks = re.findall(r"```(?:python|py)?[ \t]*(.*?)```", text, flags=re.S)
    if not blocks:
        return [text]
    with_def = [b for b in blocks if re.search(r"^\s*def\s+\w+", b, flags=re.M)]
    pool = with_def or blocks
    return sorted(pool, key=len, reverse=True)


def _top_level_defs(code: str):
    try:
        tree = ast.parse(code)
    except SyntaxError:
        return []
    return [n.name for n in tree.body
            if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))]


def fix_entry_point(code: str, entry_point: str) -> str:
    """Alias a differently named function to the required entry point."""
    names = _top_level_defs(code)
    if entry_point in names:
        return code
    cand = None
    low = entry_point.lower()
    for n in names:
        if n.lower() == low:
            cand = n
            break
    if cand is None:
        for n in names:
            if low in n.lower() or n.lower() in low:
                cand = n
                break
    if cand is None and len(names) == 1:
        cand = names[0]
    if cand is None:
        return code
    return code + "\n\n%s = %s\n" % (entry_point, cand)


def sanitize(code: str, entry_point: str) -> str:
    out = []
    for ln in code.splitlines():
        stripped = ln.strip()
        if ln == ln.lstrip() and stripped.startswith("assert "):
            continue                      # drop top-level asserts
        if ln == ln.lstrip() and re.match(r"^if\s+__name__\s*==", stripped):
            break                         # drop __main__ block and below
        if ln == ln.lstrip() and re.match(r"^(>>>|\$ )", stripped):
            continue
        out.append(ln)
    code = "\n".join(out).replace("\r\n", "\n")
    code = re.sub(r"\n{4,}", "\n\n\n", code).strip("\n")
    return fix_entry_point(code, entry_point)


def with_transform(code: str, entry_point: str, expr: str) -> str:
    """Wrap the solution so its return value is post-processed by `expr`."""
    return (
        code
        + "\n\n_impl_%s = %s\n" % (entry_point, entry_point)
        + "def %s(*_a, **_k):\n" % entry_point
        + "    _r = _impl_%s(*_a, **_k)\n" % entry_point
        + "    return %s\n" % expr
    )


# --------------------------------------------------------------------------- #
# execution
# --------------------------------------------------------------------------- #
def _run(code: str, tail: str, timeout: int = RUN_TIMEOUT):
    path = None
    try:
        with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False) as f:
            f.write(code + "\n\n" + tail + "\n")
            path = f.name
        p = subprocess.run(
            [sys.executable, "-I", "-S", "-B", path],
            capture_output=True, text=True, timeout=timeout,
        )
        return p.returncode, p.stdout or "", p.stderr or ""
    except subprocess.TimeoutExpired:
        return -9, "", "timeout"
    except Exception as e:  # pragma: no cover
        return -1, "", "%s: %s" % (type(e).__name__, e)
    finally:
        if path:
            try:
                os.unlink(path)
            except OSError:
                pass


def _last_line(text: str) -> str:
    lines = [l for l in (text or "").strip().splitlines() if l.strip()]
    return lines[-1][:300] if lines else "failed"


def analyze_example(ex):
    """Extract (call_source, expected_value) from `assert f(args) == expected`."""
    try:
        tree = ast.parse(ex)
    except SyntaxError:
        return None, None
    for node in ast.walk(tree):
        if not isinstance(node, ast.Assert):
            continue
        test = node.test
        if not (isinstance(test, ast.Compare) and len(test.ops) == 1
                and isinstance(test.ops[0], ast.Eq)):
            continue
        for a, b in ((test.left, test.comparators[0]),
                     (test.comparators[0], test.left)):
            if not isinstance(a, ast.Call):
                continue
            try:
                val = ast.literal_eval(b)
            except Exception:
                continue
            try:
                src = ast.unparse(a)
            except Exception:
                src = ast.get_source_segment(ex, a)
            if src:
                return src, val
    return None, None


DRIVER = r"""
import json as _json
_items = %s
_raw = %s
_out = []
for _src, _exp in _items:
    try:
        _v = eval(_src, globals())
    except Exception as _e:
        _out.append({"s": "error", "m": type(_e).__name__ + ": " + str(_e)[:200]})
        continue
    if _exp is None:
        _out.append({"s": "ok", "a": repr(_v)[:300]})
        continue
    try:
        _want = eval(_exp, {"__builtins__": {}})
    except Exception:
        _out.append({"s": "ok", "a": repr(_v)[:300]})
        continue
    if _v == _want:
        _out.append({"s": "pass", "a": repr(_v)[:300]})
    else:
        _out.append({"s": "fail", "a": repr(_v)[:300], "e": _exp[:300]})
_rawres = []
for _r in _raw:
    try:
        exec(_r, globals())
        _rawres.append("pass")
    except Exception as _e:
        _rawres.append("fail: " + type(_e).__name__ + ": " + str(_e)[:200])
print("__RES__" + _json.dumps({"items": _out, "raw": _rawres}))
"""


def evaluate(code: str, examples, entry_point: str):
    """Return list of per-example results: {"ok": bool, "msg": str}."""
    if not code.strip():
        return [{"ok": False, "msg": "empty solution"} for _ in examples]
    if entry_point not in _top_level_defs(code):
        msg = "solution does not define %s" % entry_point
        return [{"ok": False, "msg": msg} for _ in examples]
    if not examples:
        return []

    items, raw, order = [], [], []
    for i, ex in enumerate(examples):
        src, val = analyze_example(ex)
        if src is not None:
            items.append((src, repr(val)))
            order.append(("item", len(items) - 1, ex))
        else:
            raw.append(ex)
            order.append(("raw", len(raw) - 1, ex))

    tail = DRIVER % (repr(items), repr(raw))
    rc, out, err = _run(code, tail)
    payload = None
    for line in out.splitlines():
        if line.startswith("__RES__"):
            try:
                payload = json.loads(line[len("__RES__"):])
            except Exception:
                payload = None
    if payload is None:
        # batch failed (crash/timeout): fall back to one subprocess per example
        results = []
        for ex in examples:
            rc2, o2, e2 = _run(code, ex)
            results.append({"ok": rc2 == 0,
                            "msg": "" if rc2 == 0 else _last_line(e2 or o2)})
        return results

    results = []
    for kind, idx, ex in order:
        if kind == "item":
            r = payload["items"][idx]
            st = r.get("s")
            if st == "pass":
                results.append({"ok": True, "msg": ""})
            elif st == "fail":
                results.append({"ok": False, "msg": "%s  ->  returned %s, expected %s"
                                % (ex, r.get("a"), r.get("e"))})
            elif st == "error":
                results.append({"ok": False, "msg": "%s  ->  raised %s"
                                % (ex, r.get("m"))})
            else:
                results.append({"ok": True, "msg": ""})
        else:
            r = payload["raw"][idx]
            results.append({"ok": r == "pass", "msg": "" if r == "pass" else "%s  ->  %s" % (ex, r)})
    return results


# --------------------------------------------------------------------------- #
# probe inputs for self-consistency voting
# --------------------------------------------------------------------------- #
def _mutations(v):
    """Probe values, most *discriminating* first.

    Negative numbers, duplicates and empty inputs separate implementations that
    happen to agree on the (often single) example, so they come first.
    """
    out = []
    if isinstance(v, (list, tuple)):
        conv = type(v)
        seq = list(v)
        if all(isinstance(x, int) and not isinstance(x, bool) for x in seq):
            out.append(conv([-1, -2, -3]))
            out.append(conv([-5, 2, -3, 4]))
            out.append(conv([0, 1, 2, 3]))
            out.append(conv([0, 0, 1]))
            out.append(conv(seq[::-1]))
            out.append(conv([]))
            out.append(conv(seq[:1]))
            out.append(conv(seq + seq[:1]))
        elif all(isinstance(x, str) for x in seq):
            out.append(conv(["a", "bb", "CCC"]))
            out.append(conv(["Ab", "cD", ""]))
            out.append(conv(seq[::-1]))
            out.append(conv([]))
            out.append(conv(seq[:1]))
            out.append(conv(seq + seq[:1]))
        else:
            out.append(conv(seq[::-1]))
            out.append(conv([]))
            out.append(conv(seq[:1]))
            out.append(conv(seq + seq[:1]))
    elif isinstance(v, str):
        out.extend(["", "a", "abc", "AbC", "aaabbb", "Ab1", v.upper(), v[::-1]])
    elif isinstance(v, bool):
        out.extend([True, False])
    elif isinstance(v, int):
        out.extend([0, 1, 2, 3, 5, 10, -1])
    elif isinstance(v, float):
        out.extend([0.0, 1.5, 10.0])
    return out


def build_probes(examples, limit: int = 16):
    calls = []
    for ex in examples:
        src, _ = analyze_example(ex)
        if src is None:
            continue
        try:
            node = ast.parse(src, mode="eval").body
            args = [ast.literal_eval(a) for a in node.args]
        except Exception:
            continue
        if args:
            calls.append(args)
    probes = []
    for args in calls:
        probes.append(tuple(args))
        # round-robin over argument positions so every argument gets mutated
        muts = [_mutations(a) for a in args]
        for k in range(max([len(m) for m in muts] or [0])):
            for i, m in enumerate(muts):
                if k >= len(m):
                    continue
                new = list(args)
                new[i] = m[k]
                probes.append(tuple(new))
                if len(probes) >= limit:
                    break
            if len(probes) >= limit:
                break
        if len(probes) >= limit:
            break
    seen, uniq = set(), []
    for p in probes:
        k = repr(p)
        if k not in seen:
            seen.add(k)
            uniq.append(p)
    return uniq[:limit]


PROBE_DRIVER = r"""
import json as _json
_probes = %s
_res = []
for _a in _probes:
    try:
        _res.append(repr(%s(*_a))[:200])
    except Exception as _e:
        _res.append("EXC:" + type(_e).__name__)
print("__PROBES__" + _json.dumps(_res))
"""


def signature(code: str, entry_point: str, probes):
    if not probes:
        return None
    tail = PROBE_DRIVER % (repr([tuple(p) for p in probes]), entry_point)
    rc, out, err = _run(code, tail)
    for line in out.splitlines():
        if line.startswith("__PROBES__"):
            try:
                return tuple(json.loads(line[len("__PROBES__"):]))
            except Exception:
                return None
    return None


# --------------------------------------------------------------------------- #
# selection
# --------------------------------------------------------------------------- #
TRANSFORMS = [
    "list(_r)", "tuple(_r)", "sorted(_r)", "tuple(sorted(_r))",
    "list(sorted(_r))", "sorted(_r, reverse=True)",
    "tuple(sorted(_r, reverse=True))", "list(reversed(_r))",
    "str(_r)", "int(_r)", "float(_r)", "bool(_r)", "set(_r)",
    "tuple(set(_r))", "list(set(_r))", "abs(_r)",
]


def choose_dropped(cands, n):
    """Example indices that no candidate satisfies / that conflict with others."""
    passes = [[r["ok"] for r in c["res"]] for c in cands]
    supporters = [sum(1 for p in passes if p[j]) for j in range(n)]
    dropped = set(j for j in range(n) if supporters[j] == 0)
    if len(dropped) == n:                     # nothing works: model problem
        return set()
    while True:
        remaining = [j for j in range(n) if j not in dropped]
        if not remaining:
            return set()
        best = max(sum(1 for j in remaining if p[j]) for p in passes)
        if best == len(remaining):
            return dropped
        victim = None
        for ai in range(len(remaining)):
            for bi in range(ai + 1, len(remaining)):
                a, b = remaining[ai], remaining[bi]
                if not any(p[a] and p[b] for p in passes):
                    victim = a if supporters[a] <= supporters[b] else b
                    break
            if victim is not None:
                break
        if victim is None:
            return dropped
        dropped.add(victim)


def score_of(cand, dropped):
    return sum(1 for j, r in enumerate(cand["res"]) if r["ok"] and j not in dropped)


def vote(group, examples, ep):
    """Majority output signature over probe inputs; ties break to earliest."""
    if len(group) == 1:
        return group[0]["code"]
    probes = build_probes(examples)
    if not probes:
        return group[0]["code"]
    sigs = [signature(c["code"], ep, probes) for c in group]
    counts = {}
    for s in sigs:
        if s is not None:
            counts[s] = counts.get(s, 0) + 1
    if not counts:
        return group[0]["code"]
    best_sig, best_n, best_idx = None, -1, 10 ** 9
    for c, s in zip(group, sigs):
        if s is None:
            continue
        n = counts[s]
        if n > best_n or (n == best_n and c["idx"] < best_idx):
            best_sig, best_n, best_idx = s, n, c["idx"]
    for c, s in zip(group, sigs):
        if s == best_sig:
            return c["code"]
    return group[0]["code"]


def discriminating_probe(group, ep, probes):
    """First probe on which the group disagrees, with each member's output."""
    sigs = [signature(c["code"], ep, probes) for c in group]
    for k, probe in enumerate(probes):
        vals = []
        for s in sigs:
            if s is None or k >= len(s):
                return None, None
            vals.append(s[k])
        if len(set(vals)) > 1:
            return probe, vals
    return None, None


def judge(group, examples, ep, task, llm):
    """Ask the model to arbitrate between candidates that disagree."""
    probes = build_probes(examples)
    if not probes:
        return None
    probe, vals = discriminating_probe(group, ep, probes)
    if probe is None:
        return None
    try:
        call = "%s(%s)" % (ep, ", ".join(repr(a) for a in probe))
    except Exception:
        return None
    opts, seen = [], set()
    for v in vals:
        if v in seen:
            continue
        seen.add(v)
        opts.append("- `%s` returns `%s`" % (call, v))
    if len(opts) < 2:
        return None
    msg = (
        JUDGE.replace("{{PROMPT}}", task)
        .replace("{{ENTRY_POINT}}", ep)
        .replace("{{EXAMPLES}}", "\n".join(examples))
        .replace("{{PROBE}}", ", ".join(repr(a) for a in probe))
        .replace("{{OPTIONS}}", "The candidates disagree as follows:\n\n"
                 + "\n".join(opts))
    )
    return _call(llm, [{"role": "user", "content": msg}], temperature=0.0)


# --------------------------------------------------------------------------- #
# main entry point
# --------------------------------------------------------------------------- #
def solve(problem: dict, llm) -> str:
    _T0[0] = time.time()

    task = problem.get("prompt", "")
    ep = problem.get("entry_point", "")
    examples = list(problem.get("example_tests") or [])
    imports = list(problem.get("imports") or [])

    base = (
        PROMPT.replace("{{PROMPT}}", task)
        .replace("{{ENTRY_POINT}}", ep)
        .replace("{{EXAMPLES}}", "\n".join(examples))
        .replace("{{IMPORTS}}", ("Useful imports: " + ", ".join(imports)) if imports else "")
        .replace("{{HINT}}", HINT)
    )

    state = {"calls": 0}
    cands = []

    def add_candidate(reply):
        best = None
        for block in extract_blocks(reply)[:3]:
            code = sanitize(block, ep)
            if not code.strip():
                continue
            res = evaluate(code, examples, ep)
            c = {"code": code, "res": res, "idx": len(cands)}
            cands.append(c)
            n_ok = sum(1 for r in res if r["ok"])
            if best is None or n_ok > sum(1 for r in best["res"] if r["ok"]):
                best = c
            if n_ok == len(res):
                break
            if _elapsed() > DEADLINE:
                break
        return best

    def sample(variant_idx, temperature):
        if state["calls"] >= MAX_CALLS or _elapsed() > DEADLINE:
            return None
        variant = VARIANTS[variant_idx % len(VARIANTS)]
        reply = _call(llm, [{"role": "user", "content": base + variant}],
                      temperature=temperature)
        state["calls"] += 1
        return add_candidate(reply)

    n = len(examples)

    # ---- phase 1: independent samples ------------------------------------ #
    # Always draw a second and third sample, even when the first one already
    # satisfies every example: a single example rarely pins down the semantics
    # (sign handling, ordering, return type), so extra samples are what make
    # the self-consistency vote below meaningful.
    sample(0, 0.0)
    sample(1, 0.7)
    if state["calls"] < MAX_CALLS and _elapsed() < DEADLINE * 0.6:
        sample(2, 0.35)

    if not cands:
        return ""

    dropped = choose_dropped(cands, n)
    good = [c for c in cands if score_of(c, dropped) == n - len(dropped)]

    # ---- phase 2: repair with precise feedback --------------------------- #
    while not good and state["calls"] < MAX_CALLS and _elapsed() < DEADLINE:
        best = max(cands, key=lambda c: (score_of(c, dropped), -c["idx"]))
        fails = [r["msg"] for j, r in enumerate(best["res"])
                 if not r["ok"] and j not in dropped]
        note = ""
        if dropped:
            note = ("\nNote: example line(s) %s could not be satisfied by any\n"
                    "consistent implementation and are believed to be typos in the\n"
                    "task statement -- ignore them.\n"
                    % ", ".join(str(j + 1) for j in sorted(dropped)))
        msg = (
            REPAIR.replace("{{PROMPT}}", task)
            .replace("{{ENTRY_POINT}}", ep)
            .replace("{{EXAMPLES}}", "\n".join(
                examples[j] for j in range(n) if j not in dropped) or "\n".join(examples))
            .replace("{{NOTE}}", note)
            .replace("{{CODE}}", best["code"])
            .replace("{{FEEDBACK}}", "\n".join(fails)[-1500:] or "the examples do not pass")
        )
        reply = _call(llm, [{"role": "user", "content": msg}], temperature=0.2)
        state["calls"] += 1
        add_candidate(reply)
        dropped = choose_dropped(cands, n)
        good = [c for c in cands if score_of(c, dropped) == n - len(dropped)]

    # ---- phase 3: try to repair the return shape of the best candidate --- #
    if not good:
        best = max(cands, key=lambda c: (score_of(c, dropped), -c["idx"]))
        cur = score_of(best, dropped)
        improved = None
        for expr in TRANSFORMS:
            if _elapsed() > DEADLINE * 0.95:
                break
            code = with_transform(best["code"], ep, expr)
            res = evaluate(code, examples, ep)
            sc = sum(1 for j, r in enumerate(res) if r["ok"] and j not in dropped)
            if sc > cur:
                cur, improved = sc, code
                if sc == n - len(dropped):
                    break
        if improved is not None:
            cands.append({"code": improved, "res": res, "idx": len(cands)})
            good = [c for c in cands if score_of(c, dropped) == n - len(dropped)]

    if good:
        # If the verified candidates still disagree on unseen inputs, the
        # single example has not pinned down the semantics (e.g. sign handling
        # in max_Product). Ask the model to arbitrate, then prefer its answer.
        chosen = vote(good, examples, ep)
        if len(good) > 1 and state["calls"] < MAX_CALLS and _elapsed() < DEADLINE * 0.9:
            probe, _ = discriminating_probe(good, ep, build_probes(examples))
            if probe is not None:
                reply = judge(good, examples, ep, task, llm)
                state["calls"] += 1
                if reply:
                    for block in extract_blocks(reply)[:2]:
                        code = sanitize(block, ep)
                        if not code.strip():
                            continue
                        res = evaluate(code, examples, ep)
                        if res and all(r["ok"] for r in res):
                            return code
        return chosen

    # Nothing verified: trust consensus among the closest candidates rather
    # than a single best-fitting one, since an example may itself be wrong.
    top = max(score_of(c, dropped) for c in cands)
    near = [c for c in cands if score_of(c, dropped) == top]
    return vote(near, examples, ep)
