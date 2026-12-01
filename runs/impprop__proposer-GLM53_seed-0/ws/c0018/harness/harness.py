"""Harness for MBPP-style Python tasks (stdlib only).

Pipeline
--------
1. Ask the backbone for several independent candidate solutions.
2. Execute every candidate locally against the task's example tests.
3. Repair loop: show the model the failing code + real traceback.
4. If nothing passes the examples, fall back to *self-consistency*: pick the
   output value that the majority of candidates agree on (this fixes tasks
   whose single example is buggy, e.g. wrong expected value).
5. Otherwise pick the shortest passing candidate (MBPP reference solutions
   are terse and literal).
"""
import ast
import os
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
    return min(BUDGET_S - (time.time() - T0), 30.0)


# ---------------------------------------------------------------- extraction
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
        s = line.strip()
        if s in ("```", "```python", "```py") or s.startswith("```"):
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


# ---------------------------------------------------------------- execution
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


def _eval_calls(entry, tests):
    """Extract the argument tuples used by the example tests."""
    calls = []
    for t in tests:
        m = re.search(re.escape(entry) + r"\s*\(", t)
        if not m:
            continue
        depth, start = 0, m.end() - 1
        for i in range(start, len(t)):
            if t[i] == "(":
                depth += 1
            elif t[i] == ")":
                depth -= 1
                if depth == 0:
                    calls.append(t[start + 1:i])
                    break
    return calls


def _mutate(val):
    """Small, shape-preserving variations of an example argument."""
    outs = []
    if isinstance(val, bool):
        return outs
    if isinstance(val, int):
        for v in (val + 1, val - 1, 0, 2, abs(val) + 3):
            if v != val and v >= 0 or v < 0:
                outs.append(v)
    elif isinstance(val, str):
        outs.extend([val + "x", val.upper(), val[: max(0, len(val) // 2)], val + val])
    elif isinstance(val, list):
        if val:
            outs.append(val + val)
            outs.append(val[: max(0, len(val) - 1)])
            outs.append(val[1:] if len(val) > 1 else val)
        else:
            outs.append([1])
    elif isinstance(val, tuple):
        if val:
            outs.append(tuple(list(val) * 2))
            outs.append(val[: max(0, len(val) - 1)])
        else:
            outs.append((1,))
    return outs


def _probe_src(entry, arglists):
    """Build a probe script: run the entry point on perturbed example args."""
    variants = []
    for raw in arglists:
        try:
            vals = ast.literal_eval("(" + raw + ",)") if raw.strip() else ()
        except Exception:
            vals = None
        if not vals or any(isinstance(v, (dict, set)) for v in vals):
            continue
        for i in range(len(vals)):
            for m in _mutate(vals[i]):
                new = list(vals)
                new[i] = m
                variants.append(repr(tuple(new))[1:-1] if len(new) > 1 else repr(new[0]))
    if not variants:
        return None
    lines = []
    for v in variants[:8]:
        lines.append("try:\n    repr(%s(%s))\n    print('OK')\nexcept Exception:\n    print('ERR')" % (entry, v))
    return "\n".join(lines)


def _signature(code, entry, arglists):
    """Run the candidate on the example arguments, return printed outputs."""
    if not arglists:
        return None
    lines = ["import sys"]
    lines.append(code)
    for a in arglists:
        lines.append("try:\n    print(repr(%s(%s)))\nexcept Exception as e:\n    print('ERR', type(e).__name__)" % (entry, a))
    src = "\n".join(lines)
    with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False) as f:
        f.write(src)
        path = f.name
    try:
        try:
            p = subprocess.run([sys.executable, "-I", "-S", "-B", path],
                               capture_output=True, text=True, timeout=6.0)
        except subprocess.TimeoutExpired:
            return None
        if p.returncode != 0:
            return None
        return tuple((p.stdout or "").split())
    finally:
        try:
            os.unlink(path)
        except OSError:
            pass


def _robustness(code, entry, arglists):
    """Number of perturbed inputs on which the candidate raises (or hangs)."""
    src = _probe_src(entry, arglists)
    if not src:
        return 0
    with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False) as f:
        f.write(code + "\n\n" + src + "\n")
        path = f.name
    try:
        try:
            p = subprocess.run([sys.executable, "-I", "-S", "-B", path],
                               capture_output=True, text=True, timeout=5.0)
        except subprocess.TimeoutExpired:
            return 99
        out = (p.stdout or "")
        return out.count("ERR")
    finally:
        try:
            os.unlink(path)
        except OSError:
            pass


# ---------------------------------------------------------------- prompts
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
        "- Keep it simple and correct for arbitrary inputs of the same shape.\n%s"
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


# ---------------------------------------------------------------- main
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

    # ---- phase 1: independent samples
    temps = [0.0, 0.7, 0.4]
    base_msgs = [{"role": "user", "content": _user_prompt(problem)}]
    for i in range(3):
        if calls["n"] >= MAX_CALLS or _left() <= 10.0:
            break
        reply = chat(base_msgs, temperature=temps[i], max_tokens=700)
        code = extract_code(reply)
        if code:
            add(code)

    # ---- phase 2: execution filter
    passing, failing = [], []
    for code in candidates:
        if _left() <= 2.0:
            break
        if not _defines(code, entry):
            failing.append((code, "missing " + entry))
            continue
        ok, out = _run(code, tests, timeout=min(6.0, _left()))
        (passing if ok else failing).append((code, out))

    # ---- phase 3: repair loop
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

    # ---- phase 4: choose
    if passing:
        if len(passing) > 1:
            arglists = _eval_calls(entry, tests)
            scored = []
            for code, _ in passing:
                if _left() > 4.0:
                    err = _robustness(code, entry, arglists)
                else:
                    err = 0
                scored.append((err, len(code), code))
            scored.sort(key=lambda x: (x[0], x[1]))
            return scored[0][2]
        return passing[0][0]

    # ---- phase 5: majority vote on behaviour (handles buggy examples)
    arglists = _eval_calls(entry, tests)
    if arglists:
        sigs = {}
        for code in candidates:
            if not _defines(code, entry):
                continue
            s = _signature(code, entry, arglists)
            if s is None:
                continue
            sigs.setdefault(s, []).append(code)
        if sigs:
            best = max(sigs.values(), key=len)
            if len(best) >= 2 or len(sigs) == 1:
                return min(best, key=len)

    if candidates:
        good = [c for c in candidates if _defines(c, entry)]
        pool = good or candidates
        return min(pool, key=len)
    return "def %s(*args, **kwargs):\n    raise NotImplementedError\n" % entry
