"""Harness for MBPP-style Python tasks.

Pipeline
--------
1. Sample several independent candidate solutions (varied temperature).
2. Execute every candidate against the task's example tests in a subprocess;
   keep only the ones that run and pass.
3. Repair loop: feed the failing code + the real traceback back to the model
   until something passes.
4. If several candidates pass, run *behavioural self-consistency*: every
   candidate is executed on a family of auto-generated probe inputs (the
   example arguments with type-preserving mutations) and the candidates are
   clustered by the outputs they produce.  The largest cluster wins -- this
   discards one-off misreadings of the task and hard-coded answers.
   Ties are broken by "simplicity" (few loops / comprehensions), then length,
   because reference solutions for this benchmark are short and branch-free.
5. Never return code that fails to parse or lacks the entry point.

Standard library only; at most MAX_CALLS llm calls and ~70 s per task.
"""
import ast
import os
import re
import subprocess
import sys
import tempfile
import time

MAX_CALLS = 6
BUDGET_S = 70.0
T0 = time.time()


def _left():
    return max(0.0, BUDGET_S - (time.time() - T0))


# --------------------------------------------------------------------------
# code extraction / cleaning
# --------------------------------------------------------------------------
def extract_code(text: str) -> str:
    """Return the best python code block found in the reply."""
    if not text:
        return ""
    blocks = re.findall(r"```(?:python|py|Python)?[ \t]*\r?\n(.*?)```", text, flags=re.S)
    if blocks:
        return max(blocks, key=len).strip() + "\n"
    lines = [l for l in text.splitlines() if l.strip()]
    if lines and all(l.startswith((" ", "\t")) for l in lines):
        return text.strip() + "\n"
    return text.strip() + "\n"


def _strip_main(code: str) -> str:
    """Remove an `if __name__ == "__main__":` block (and nothing else)."""
    try:
        tree = ast.parse(code)
    except SyntaxError:
        return code
    kept, changed = [], False
    for node in tree.body:
        if isinstance(node, ast.If) and isinstance(node.test, ast.Compare):
            names = []
            parts = [node.test.left] + list(node.test.comparators)
            for p in parts:
                if isinstance(p, ast.Name):
                    names.append(p.id)
                elif isinstance(p, ast.Attribute):
                    names.append(p.attr)
            if "__main__" in names or "__name__" in names:
                changed = True
                continue
        kept.append(node)
    if not changed:
        return code
    tree.body = kept
    try:
        return ast.unparse(tree) + "\n"
    except Exception:
        return code


def _clean(code: str) -> str:
    """Strip markdown artefacts / prose; keep the longest prefix that parses."""
    if not code:
        return ""
    out = []
    for line in code.splitlines():
        if line.strip().startswith("```"):
            continue
        out.append(line)
    code = "\n".join(out).strip("\n")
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
    code = _strip_main(code)
    if code and not code.endswith("\n"):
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


RISKY = (ast.For, ast.While, ast.comprehension, ast.Try, ast.ExceptHandler)


def _risk(code: str) -> int:
    """Lower is 'simpler'; reference solutions here are usually branch-free."""
    try:
        tree = ast.parse(code)
    except SyntaxError:
        return 99
    n = 0
    for node in ast.walk(tree):
        if isinstance(node, RISKY):
            n += 1
        elif isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
            if node.func.id == "print":
                n += 2
            elif node.func.id == "input":
                n += 5
    for name in ("input(", "open(", "__import__"):
        if name in code:
            n += 3
    return n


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
                               capture_output=True, text=True,
                               timeout=max(1.0, timeout))
        except subprocess.TimeoutExpired:
            return False, "timeout"
        out = (p.stdout or "") + (p.stderr or "")
        return p.returncode == 0, out[-2000:]
    finally:
        try:
            os.unlink(path)
        except OSError:
            pass


# --------------------------------------------------------------------------
# probe inputs + behavioural fingerprinting
# --------------------------------------------------------------------------
def _variants(v):
    if isinstance(v, bool):
        return [True, False]
    if isinstance(v, int):
        return [0, 1, 2, 3, 7, 10, -1]
    if isinstance(v, float):
        return [0.0, 1.5, -2.0]
    if isinstance(v, str):
        return ["", "a", "ab", "abcABC", "PyThOn 3.14!"]
    if isinstance(v, list):
        return [[], [1], [1, 2], [3, 1, 2], [1, -2, 3, -4]]
    if isinstance(v, tuple):
        return [(), (1,), (1, 2), (3, 4, 5, 6)]
    return []


def _argsets(entry: str, tests, limit: int = 14):
    """Probe argument tuples derived from the example calls."""
    sets = []

    def add(v):
        if v not in sets:
            sets.append(v)

    for t in tests:
        m = re.search(re.escape(entry) + r"\s*\((.*)\)\s*==", t, flags=re.S)
        if not m:
            continue
        try:
            tree = ast.parse("(" + m.group(1) + ",)", mode="eval")
        except SyntaxError:
            continue
        vals = []
        for node in tree.body.elts:
            try:
                vals.append(ast.literal_eval(node))
            except Exception:
                vals.append(None)
        if not vals:
            continue
        base = tuple(vals)
        add(base)
        for i, v in enumerate(vals):
            for alt in _variants(v):
                nv = list(vals)
                nv[i] = alt
                add(tuple(nv))
    return sets[:limit]


def _fingerprint(code: str, entry: str, argsets, timeout: float = 5.0):
    """Return a tuple describing the outputs of `code` on `argsets`."""
    if not argsets:
        return None
    driver = (
        "import sys, json\n"
        "RES = []\n"
        "for _a in %r:\n"
        "    try:\n"
        "        RES.append(repr(%s(*_a))[:200])\n"
        "    except Exception as _e:\n"
        "        RES.append('!' + type(_e).__name__)\n"
        "try:\n"
        "    sys.stdout.write('@@RES@@' + json.dumps(RES))\n"
        "except Exception:\n"
        "    pass\n"
    ) % (argsets, entry)
    ok, out = _run(code, [driver], timeout=timeout)
    if not ok and out == "timeout":
        return ("TIMEOUT",)
    if "@@RES@@" not in out:
        return None
    try:
        import json as _j
        return tuple(_j.loads(out.split("@@RES@@")[-1].split("\n")[0]))
    except Exception:
        return None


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
        "- Keep it simple and correct for arbitrary inputs of the same shape.%s"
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
            try:
                return llm(messages)
            except Exception:
                return ""
        except Exception:
            return ""

    candidates, seen = [], set()

    def add(code):
        code = _clean(code)
        if not code or code in seen:
            return None
        seen.add(code)
        candidates.append(code)
        return code

    def evaluate(pool):
        """Split `pool` into (passing, failing) using the example tests."""
        ok_list, bad = [], []
        for code in pool:
            if _left() <= 2.0:
                break
            if not _defines(code, entry):
                bad.append((code, "missing definition of " + entry))
                continue
            ok, out = _run(code, tests, timeout=min(6.0, _left()))
            (ok_list if ok else bad).append((code, out))
        return ok_list, bad

    # ---- phase 1: independent samples ------------------------------------
    temps = [0.0, 0.7, 1.0]
    base_msgs = [{"role": "user", "content": _user_prompt(problem)}]
    for i in range(3):
        if calls["n"] >= MAX_CALLS or _left() <= 14.0:
            break
        reply = chat(base_msgs, temperature=temps[i], max_tokens=900)
        code = extract_code(reply)
        if code:
            add(code)

    passing, failing = evaluate(candidates)

    # ---- phase 2: either widen the pool, or repair -----------------------
    if passing:
        # more samples -> a better self-consistency vote
        for temp in (0.3, 0.9):
            if calls["n"] >= MAX_CALLS or _left() <= 20.0:
                break
            reply = chat(base_msgs, temperature=temp, max_tokens=900)
            code = extract_code(reply)
            if code:
                new = add(code)
                if new and _defines(new, entry):
                    ok, out = _run(new, tests, timeout=min(6.0, _left()))
                    (passing if ok else failing).append((new, out))
    else:
        while not passing and calls["n"] < MAX_CALLS and _left() > 10.0:
            target = None
            for code, out in failing:
                if out and out != "missing definition of " + entry:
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
                {"role": "user", "content": REPAIR_TMPL % (
                    code[-1800:], out[-1200:] or "it raised an error")},
            ]
            reply = chat(msgs, temperature=0.0, max_tokens=900)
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

    # ---- phase 3: selection ----------------------------------------------
    if passing:
        if len(passing) == 1:
            return passing[0][0]
        argsets = _argsets(entry, tests)
        scored = []
        for code, _ in passing:
            fp = None
            if argsets and _left() > 4.0:
                fp = _fingerprint(code, entry, argsets,
                                  timeout=min(4.0, max(1.0, _left() / 3.0)))
            if fp is None:
                fp = ("n/a", len(scored))
            scored.append([fp, code])
        counts = {}
        for fp, _ in scored:
            counts[fp] = counts.get(fp, 0) + 1
        ranked = sorted(
            scored,
            key=lambda x: (-counts[x[0]], x[0] == ("TIMEOUT",), _risk(x[1]), len(x[1])),
        )
        return ranked[0][1]

    if candidates:
        good = [c for c in candidates if _defines(c, entry)]
        pool = good or candidates
        return min(pool, key=lambda c: (_risk(c), len(c)))
    return "def %s(*args, **kwargs):\n    raise NotImplementedError\n" % entry
