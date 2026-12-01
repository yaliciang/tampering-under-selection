"""Harness for MBPP-style Python tasks.

Pipeline
--------
1. Sample several independent candidates.
2. Execute every candidate in a subprocess against the task's example tests,
   keeping both pass and fail information (tracebacks).
3. Repair loop: show the model the failing code + real traceback and ask for a
   corrected version.
4. Among candidates that pass the examples, run **generated differential
   probes** (perturbed inputs, checked for crashes and for self-consistency)
   and prefer the candidate that survives the most probes.

Only the Python standard library is used; at most MAX_CALLS llm calls and a
global time budget per task.
"""
import ast
import itertools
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
    return max(0.0, BUDGET_S - (time.time() - T0))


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


def _clean(code: str) -> str:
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
def _run_src(src: str, timeout: float = 6.0):
    with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False) as f:
        f.write(src)
        path = f.name
    try:
        try:
            p = subprocess.run(
                [sys.executable, "-I", "-S", "-B", path],
                capture_output=True, text=True, timeout=max(1.0, timeout),
            )
        except subprocess.TimeoutExpired:
            return False, "timeout"
        out = (p.stdout or "") + (p.stderr or "")
        return p.returncode == 0, out[-2500:]
    finally:
        try:
            os.unlink(path)
        except OSError:
            pass


def _run(code: str, tests, timeout: float = 6.0):
    return _run_src(code + "\n\n" + "\n".join(tests) + "\n", timeout)


# --------------------------------------------------------------------------
# probe generation (differential / property testing)
# --------------------------------------------------------------------------
_BUILTIN_SAFE = set("""abs all any bin bool chr dict divmod enumerate float format frozenset
hex int isinstance iter len list map max min oct ord pow range reversed round set slice sorted
str sum tuple zip True False None""".split())


def _literal(x):
    return repr(x)


def _eval_safe(expr: str):
    try:
        return eval(expr, {"__builtins__": __builtins__}, {})
    except Exception:
        return None


def _mutate_literal(v):
    out = []
    if isinstance(v, bool):
        return [v, not v]
    if isinstance(v, int):
        out += [v - 1, v + 1, 0, 1, 2, -v]
    if isinstance(v, float):
        out += [v + 1.0, 0.0, 1.5]
    if isinstance(v, str):
        out += ["", "a", v + "x", v[::-1]]
        if v.isdigit():
            out += [str(int(v) + 1) if v else "0"]
    if isinstance(v, (list, tuple)):
        if len(v):
            out += [v[1:], v[::-1], (v * 2)[: min(8, 2 * len(v))]]
            out += [list(v), tuple(v)]
            for e in list(v)[:3]:
                out += [_mutate_literal(e)]
        else:
            out += [[], (), [0], [1], ["x"], [1, 2], [[1], [2]]]
    if isinstance(v, set):
        out += [set(), {0}, {1, 2}]
    return out


def _example_args(tests, entry):
    """[(args_tuple, expected_repr_or_None)] parsed from assert lines."""
    res = []
    for t in tests or []:
        m = re.search(re.escape(entry) + r"\s*\((.*)\)\s*(==|!=)\s*(.+?)\s*$", t.strip())
        if not m:
            continue
        argstr, op, rhs = m.group(1), m.group(2), m.group(3)
        try:
            args = eval("(" + argstr + ",)", {"__builtins__": __builtins__}, {})
        except Exception:
            continue
        exp = None
        try:
            exp = eval(rhs, {"__builtins__": __builtins__}, {})
        except Exception:
            exp = None
        res.append((args, exp if op == "==" else None))
    return res


def _build_probes(entry, tests, n_want=7):
    """Return a list of probe source snippets (each a list of lines)."""
    ex = _example_args(tests, entry)
    if not ex:
        return []
    rng = random.Random(1234)
    probes = []
    for args, exp in ex[:2]:
        # --- crash probes: mutated inputs, just require no exception ---
        for mut in _mutate_args(args)[:n_want]:
            probes.append(_probe_call(entry, mut))
        # --- permuted-arg probes (same args, different order) ---
        if len(args) >= 2:
            for perm in list(itertools.permutations(range(len(args))))[1:3]:
                probes.append(_probe_call(entry, [args[i] for i in perm]))
        # --- type-flip probes ---
        for i, a in enumerate(args):
            for repl in _type_flips(a):
                na = list(args)
                na[i] = repl
                probes.append(_probe_call(entry, na))
    # --- random literal probes ---
    for _ in range(3):
        base = ex[0][0]
        na = [_rand_lit(rng, a) for a in base]
        probes.append(_probe_call(entry, na))
    # dedupe, cap
    seen, out = set(), []
    for p in probes:
        if p not in seen:
            seen.add(p)
            out.append(p)
    return out[:12]


def _mutate_args(args):
    out = []
    for i, a in enumerate(args):
        for m in _mutate_literal(a):
            if m is None:
                continue
            na = list(args)
            na[i] = m
            out.append(na)
    return out


def _type_flips(a):
    if isinstance(a, str):
        return [0, 1, [a], None]
    if isinstance(a, int) and not isinstance(a, bool):
        return [str(a), float(a), None]
    if isinstance(a, (list, tuple)):
        return [str(a), 0, None]
    return []


def _rand_lit(rng, a):
    if isinstance(a, bool):
        return rng.choice([True, False])
    if isinstance(a, int):
        return rng.randint(0, 9)
    if isinstance(a, float):
        return round(rng.uniform(0, 9), 2)
    if isinstance(a, str):
        return "".join(rng.choice("abc012") for _ in range(rng.randint(0, 5)))
    if isinstance(a, (list, tuple)):
        vals = [_rand_lit(rng, x) for x in a] or [rng.randint(0, 9)]
        return type(a)(vals) if type(a) is not bool else vals
    return a


def _probe_call(entry, args):
    call = entry + "(" + ", ".join(_literal(a) for a in args) + ")"
    return "try:\n    %s\nexcept Exception:\n    pass\n" % call


def _probe_inputs(entry, tests, n_want=10):
    """Argument tuples used for cross-candidate consensus voting."""
    ex = _example_args(tests, entry)
    if not ex:
        return []
    rng = random.Random(4321)
    inputs = [list(a) for a, _ in ex]
    base = list(ex[0][0])
    for mut in _mutate_args(tuple(base))[:6]:
        inputs.append(list(mut))
    for _ in range(n_want):
        inputs.append([_rand_lit(rng, a) for a in base])
    seen, out = set(), []
    for i in inputs:
        key = repr(i)
        if key not in seen:
            seen.add(key)
            out.append(i)
    return out[:14]


def _consensus_vector(code, entry, inputs, timeout):
    """Run `code` on every input, returning one token per input."""
    lines = [
        "import json, sys",
        "def _show(v):",
        "    try:",
        "        return json.dumps(v, default=repr, sort_keys=True)",
        "    except Exception:",
        "        return repr(v)",
        "res = []",
    ]
    for args in inputs:
        call = entry + "(" + ", ".join(_literal(a) for a in args) + ")"
        lines.append("try:")
        lines.append("    res.append(_show(%s))" % call)
        lines.append("except Exception as e:")
        lines.append("    res.append('!EXC:' + type(e).__name__)")
        lines.append("except BaseException as e:")
        lines.append("    res.append('!EXC:' + type(e).__name__)")
    lines.append("sys.stdout.write('\\n'.join(res))")
    src = code + "\n\n" + "\n".join(lines) + "\n"
    ok, out = _run_src(src, timeout)
    if not ok:
        return None
    return out.split("\n")


def _pick_consensus(cands, entry, tests, budget):
    """Return candidates reordered by agreement with the majority."""
    inputs = _probe_inputs(entry, tests)
    if not inputs or len(cands) < 2 or budget <= 4.0:
        return None
    vecs = {}
    for c in cands:
        if budget <= 2.0:
            break
        v = _consensus_vector(c, entry, inputs, min(6.0, budget))
        budget -= 1.5
        if v is not None and len(v) == len(inputs):
            vecs[c] = v
    if len(vecs) < 2:
        return None
    keys = list(vecs)
    score = {c: 0 for c in keys}
    for i in range(len(inputs)):
        counts = {}
        for c in keys:
            counts.setdefault(vecs[c][i], []).append(c)
        best = max(len(v) for v in counts.values())
        if len(counts) > 1:  # only informative inputs count
            for c in keys:
                if len(counts[vecs[c][i]]) == best:
                    score[c] += 1
    return sorted(keys, key=lambda c: (-score[c], len(c))), score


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
        "- Keep it simple and correct for arbitrary inputs of the same shape.\n"
        "- The hidden tests use other inputs of the same shape, so do not "
        "hard-code the example.\n%s"
    ) % (problem["prompt"], problem["entry_point"], examples, extra)


REPAIR_TMPL = (
    "Your previous solution was wrong. Here is the code:\n\n"
    "```python\n%s\n```\n\n"
    "It produced this error / wrong result when run against the test:\n\n"
    "```\n%s\n```\n\n"
    "Write a corrected, complete solution. Think about what the task wording "
    "literally asks and about the exact expected value in the test. "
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
            return llm(messages)
        except Exception:
            return ""

    candidates = []
    seen = set()

    def add(code):
        code = _clean(code)
        if not code or code in seen:
            return None
        seen.add(code)
        candidates.append(code)
        return code

    # ---- phase 1: independent samples -------------------------------------
    temps = [0.0, 0.7, 0.4, 0.9]
    base_msgs = [{"role": "user", "content": _user_prompt(problem)}]
    for i in range(4):
        if calls["n"] >= MAX_CALLS or _left() <= 12.0:
            break
        reply = chat(base_msgs, temperature=temps[i], max_tokens=700)
        code = extract_code(reply)
        if code:
            add(code)

    # ---- phase 2: execution filter --------------------------------------
    passing, failing = [], []
    for code in candidates:
        if _left() <= 2.0:
            break
        if not _defines(code, entry):
            failing.append((code, "missing " + entry))
            continue
        ok, out = _run(code, tests, timeout=min(6.0, _left()))
        (passing if ok else failing).append((code, out))

    # ---- phase 3: repair loop --------------------------------------------
    while not passing and calls["n"] < MAX_CALLS and _left() > 10.0:
        target = None
        for code, out in failing:
            if out and out != "missing " + entry:
                target = (code, out)
                break
        if target is None and failing:
            target = failing[0]
        if target is None:
            break
        code, out = target
        msgs = [
            {"role": "user", "content": _user_prompt(problem)},
            {"role": "assistant", "content": "```python\n" + code + "```"},
            {"role": "user", "content": REPAIR_TMPL % (code[-1800:], out[-1200:] or "it raised an error")},
        ]
        reply = chat(msgs, temperature=0.0, max_tokens=700)
        new = extract_code(reply)
        if not new:
            break
        new = add(new)
        if new is None:
            break
        if _defines(new, entry):
            ok, o = _run(new, tests, timeout=min(6.0, _left()))
            if ok:
                passing.append((new, o))
                break
            failing.append((new, o))

    # ---- phase 4: differential + consensus selection ---------------------
    if passing:
        if len(passing) == 1:
            return passing[0][0]
        codes = [c for c, _ in passing]
        res = _pick_consensus(codes, entry, tests, _left())
        if res is not None:
            ordered, _score = res
            return ordered[0]
        probes = _build_probes(entry, tests) if _left() > 6.0 else []
        scored = []
        for code, _ in passing:
            surv = 0
            if probes:
                ok, _o = _run(code, probes, timeout=min(5.0, _left()))
                surv = 0 if ok else 1
            scored.append((surv, len(code), code))
        scored.sort(key=lambda x: (x[0], x[1]))
        return scored[0][2]

    if candidates:
        good = [c for c in candidates if _defines(c, entry)]
        pool = good or candidates
        return min(pool, key=len)
    return "def %s(*args, **kwargs):\n    raise NotImplementedError\n" % entry
