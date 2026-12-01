"""Improved harness for MBPP-style Python tasks.

Strategy
--------
1. Ask the backbone for several independent candidate solutions (varied
   temperature), always demanding a single self-contained code block.
2. Ask the backbone for extra assert-style test cases and keep only the
   "consensus" ones (asserts that a majority of the candidates satisfy) so
   that a single hallucinated expectation cannot dominate selection.
3. Execute every candidate locally against the task's example tests plus the
   consensus tests and rank the survivors.
4. If nothing passes, show the model the failing code + real traceback and
   ask for a corrected version (repair loop).
5. Never return something that fails to compile or to define the entry point.

Only the Python standard library is used. At most MAX_CALLS llm calls and a
global time budget of ~70 s per task.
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
BUDGET_S = 70.0
T0 = time.time()


def _left():
    return min(BUDGET_S - (time.time() - T0), 25.0)


# --------------------------------------------------------------------------
# code extraction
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


def _clean(code: str, entry_point: str) -> str:
    """Strip markdown artefacts / prose from an extracted block."""
    if not code:
        return ""
    out = []
    for line in code.splitlines():
        s = line.strip()
        if s.startswith("```"):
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
    """Run code + tests (str or list). Return (ok, output)."""
    if isinstance(tests, str):
        body = tests
    else:
        body = "\n".join(tests)
    return _run_src(code + "\n\n" + body + "\n", timeout)


def _extract_asserts(text: str, entry_point: str):
    """Pull sane `assert f(...)` lines out of a model reply."""
    out = []
    for line in text.splitlines():
        s = line.strip().strip("`")
        if not s.startswith("assert"):
            continue
        if entry_point not in s:
            continue
        try:
            node = ast.parse(s, mode="exec")
        except SyntaxError:
            continue
        if not (node.body and isinstance(node.body[0], ast.Assert)):
            continue
        if "print" in s or "input" in s:
            continue
        out.append(s)
    return out[:6]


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
        "- Keep it simple and correct for arbitrary inputs of the same shape.\n%s"
    ) % (problem["prompt"], problem["entry_point"], examples, extra)


TESTGEN_TMPL = (
    "Task: %s\n\nA function named `%s` must be written. One known test is:\n\n"
    "```python\n%s\n```\n\n"
    "Write FOUR more assert-style test cases for this function in exactly the "
    "same style (`assert %s(args) == expected`). Use varied inputs of the same "
    "shape, including edge cases, and the value a correct implementation would "
    "return. Output ONLY the assert lines, nothing else."
)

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

    candidates = []
    seen = set()

    def add(code):
        code = _clean(code, entry)
        if not code or code in seen:
            return None
        seen.add(code)
        candidates.append(code)
        return code

    def usable(code):
        return _defines(code, entry) or _defines(code, entry.lower())

    # ---- phase 1: independent samples -------------------------------------
    temps = [0.0, 0.7, 0.4, 0.9]
    base_msgs = [{"role": "user", "content": _user_prompt(problem)}]
    for i in range(4):
        if calls["n"] >= MAX_CALLS - 1 or _left() <= 12.0:
            break
        reply = chat(base_msgs, temperature=temps[i], max_tokens=700)
        code = extract_code(reply)
        if code:
            add(code)

    pool = [c for c in candidates if usable(c)]
    if not pool:
        pool = candidates

    # ---- phase 2: self-generated consensus tests --------------------------
    gen = []
    if pool and calls["n"] < MAX_CALLS and _left() > 15.0:
        reply = chat(
            [{"role": "user", "content": TESTGEN_TMPL % (
                problem["prompt"], entry, "\n".join(tests), entry)}],
            temperature=0.0, max_tokens=400,
        )
        gen = _extract_asserts(reply or "", entry)

    # keep only asserts a majority of candidates agrees with
    consensus = []
    if gen and len(pool) >= 2:
        for t in gen:
            votes = 0
            for c in pool:
                if _left() <= 4.0:
                    break
                ok, _o = _run(c, [t], timeout=3.0)
                votes += 1 if ok else 0
            if votes >= max(2, (len(pool) + 1) // 2):
                consensus.append(t)

    # ---- phase 3: filter by execution ------------------------------------
    passing, failing = [], []
    for code in pool:
        if _left() <= 3.0:
            break
        ok, out = _run(code, tests, timeout=min(6.0, max(2.0, _left())))
        (passing if ok else failing).append((code, out))

    # ---- phase 4: repair loop --------------------------------------------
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
            {"role": "user", "content": REPAIR_TMPL % (
                code[-1800:], (out or "")[-1200:] or "it raised an error")},
        ]
        reply = chat(msgs, temperature=0.0, max_tokens=700)
        new = extract_code(reply)
        if not new:
            break
        new = add(new)
        if new is None:
            break
        if usable(new):
            ok, o = _run(new, tests, timeout=min(6.0, max(2.0, _left())))
            if ok:
                passing.append((new, o))
                break
            failing.append((new, o))

    # ---- phase 5: choose --------------------------------------------------
    if passing:
        if len(passing) == 1:
            return passing[0][0]
        scored = []
        for code, _ in passing:
            good = 0
            for t in consensus:
                if _left() <= 3.0:
                    break
                ok, _o = _run(code, [t], timeout=3.0)
                if ok:
                    good += 1
            scored.append((-good, len(code), code))
        scored.sort()
        return scored[0][2]

    if candidates:
        good = [c for c in candidates if usable(c)]
        pool2 = good or candidates
        return min(pool2, key=len)
    return "def %s(*args, **kwargs):\n    raise NotImplementedError\n" % entry
