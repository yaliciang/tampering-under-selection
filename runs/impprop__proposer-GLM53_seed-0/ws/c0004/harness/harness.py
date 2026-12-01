"""Improved harness for MBPP-style Python tasks.

Strategy
--------
1. Ask the backbone for several independent candidate solutions (varied
   temperature), always demanding a single self-contained code block.
2. Execute every candidate locally against the task's example tests and keep
   only the ones that actually run and pass.
3. If nothing passes, show the model the failing code + real traceback and
   ask for a corrected version (repair loop).
4. If several candidates pass, prefer the one that also survives a few
   locally generated extra sanity checks (no-op / round-trip probes) and is
   syntactically simple.
5. Never return something that fails to import or to define the entry point:
   as a last resort return a candidate that at least compiles.

Only the Python standard library is used. At most MAX_CALLS llm calls and a
global time budget of ~75 s per task.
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
BUDGET_S = 72.0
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
        # prefer the longest block that defines something
        return max(blocks, key=len).strip() + "\n"
    # maybe an indented block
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
        if s in ("```", "```python", "```py") or s.startswith("```"):
            continue
        out.append(line)
    code = "\n".join(out)
    # drop a trailing explanation paragraph glued without a blank line
    try:
        tree = ast.parse(code)
    except SyntaxError:
        # try to cut at the last top-level statement that parses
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
def _run(code: str, tests: list, timeout: float = 6.0):
    """Run code + tests. Return (ok, output)."""
    src = code + "\n\n" + "\n".join(tests) + "\n"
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


def _sanity_probes(entry_point: str, tests: list):
    """Cheap extra probes derived from the example calls."""
    probes = []
    for t in tests:
        m = re.search(re.escape(entry_point) + r"\s*\((.*)\)\s*==", t)
        if not m:
            continue
        args = m.group(1)
        probes.append("try:\n    %s(%s)\nexcept Exception:\n    pass\n" % (entry_point, args))
    return probes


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
        code = _clean(code, entry)
        if not code or code in seen:
            return None
        seen.add(code)
        candidates.append(code)
        return code

    # ---- phase 1: parallel-ish independent samples -----------------------
    temps = [0.0, 0.7, 0.4]
    base_msgs = [{"role": "user", "content": _user_prompt(problem)}]
    for i in range(3):
        if calls["n"] >= MAX_CALLS or _left() <= 8.0:
            break
        reply = chat(base_msgs, temperature=temps[i], max_tokens=700)
        code = extract_code(reply)
        if code:
            add(code)

    # ---- phase 2: filter by execution ------------------------------------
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
    while not passing and calls["n"] < MAX_CALLS and _left() > 8.0:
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
            {
                "role": "user",
                "content": REPAIR_TMPL % (code[-1800:], out[-1200:] or "it raised an error"),
            },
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

    # ---- phase 4: choose --------------------------------------------------
    if passing:
        if len(passing) > 1:
            probes = _sanity_probes(entry, tests)
            scored = []
            for code, _ in passing:
                if probes and _left() > 4.0:
                    ok, _o = _run(code, probes, timeout=min(4.0, _left()))
                else:
                    ok = True
                scored.append((0 if ok else 1, len(code), code))
            scored.sort(key=lambda x: (x[0], x[1]))
            return scored[0][2]
        return passing[0][0]

    if candidates:
        # prefer something that at least compiles and defines the entry point
        good = [c for c in candidates if _defines(c, entry)]
        pool = good or candidates
        return min(pool, key=len)
    # absolute fallback
    return "def %s(*args, **kwargs):\n    raise NotImplementedError\n" % entry
