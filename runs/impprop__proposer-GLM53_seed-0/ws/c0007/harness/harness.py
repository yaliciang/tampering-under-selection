"""Improved harness for MBPP-style Python tasks.

Strategy
--------
1. Ask the backbone for several independent candidate solutions (varied
   temperature), always demanding a single self-contained code block.
2. Execute every candidate locally against the task's example tests and keep
   only the ones that actually run and pass.
3. If nothing passes, show the model the failing code + real traceback and
   ask for a corrected version (repair loop).
4. If several candidates pass the example, break the tie with a
   *behavioural majority vote*: generate extra probe inputs (from the model
   itself and by mutating the example call), run every candidate on them and
   prefer the candidate that agrees with the consensus of the others.
   Candidates that all behave identically give no signal, so this only
   changes the decision when candidates genuinely disagree -- exactly the
   cases where picking the shortest one is a coin flip.
5. Never return something that fails to import or to define the entry point:
   as a last resort return a candidate that at least compiles.

Only the Python standard library is used. At most MAX_CALLS llm calls and a
global time budget of ~72 s per task.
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


def _run(code: str, tests: list, timeout: float = 6.0):
    """Run code + tests. Return (ok, output)."""
    return _run_src(code + "\n\n" + "\n".join(tests) + "\n", timeout)


def _extract_calls(entry_point: str, text: str):
    """Return the argument strings of every `entry_point(...)` call in text."""
    calls = []
    for m in re.finditer(re.escape(entry_point) + r"\s*\(", text):
        i = m.end()
        depth = 1
        instr = None
        j = i
        while j < len(text) and depth:
            c = text[j]
            if instr:
                if c == "\\":
                    j += 2
                    continue
                if c == instr:
                    instr = None
            elif c in "\"'":
                instr = c
            elif c == "(":
                depth += 1
            elif c == ")":
                depth -= 1
            j += 1
        if depth == 0 and j > i:
            calls.append(text[i:j - 1])
    return calls


RUNNER = r'''
import json as _json
CALLS = %s
ENTRY = %r
_out = []
for _i, _a in enumerate(CALLS):
    try:
        _r = eval(ENTRY + "(" + _a + ")")
        _out.append([_i, repr(_r)])
    except Exception as _e:
        _out.append([_i, "ERR:" + type(_e).__name__])
print("###RESULTS###" + _json.dumps(_out))
'''


def _behaviour(code: str, calls: list, entry: str, timeout: float = 6.0):
    """Run `code` on every argument string; return {index: repr-string}."""
    if not calls:
        return {}
    src = code + "\n\n" + (RUNNER % (_json_dumps(calls), entry))
    ok, out = _run_src(src, timeout)
    if not ok:
        return {}
    for line in (out or "").splitlines():
        if line.startswith("###RESULTS###"):
            try:
                data = json.loads(line[len("###RESULTS###"):])
            except Exception:
                return {}
            res = {}
            for item in data:
                if isinstance(item, list) and len(item) == 2 and isinstance(item[0], int):
                    res[item[0]] = str(item[1])
            return res
    return {}


def _json_dumps(obj):
    return json.dumps(obj)


def _mutate_args(args: str):
    """Derive a couple of extra probe inputs from an example call."""
    out = []
    # strings -> a couple of variants
    for m in re.finditer(r'"([^"]*)"', args):
        s = m.group(1)
        for cand in (s + "x", "a b", s.upper(), s + " " + s):
            out.append(args[:m.start()] + '"' + cand + '"' + args[m.end():])
        break
    # lists -> rotate / extend
    m = re.search(r"\[([^\[\]]*)\]", args)
    if m:
        inner = [x.strip() for x in m.group(1).split(",") if x.strip()]
        if inner:
            out.append(args[:m.start()] + "[" + ", ".join(inner[1:] + inner[:1]) + "]" + args[m.end():])
            out.append(args[:m.start()] + "[" + ", ".join(inner + [inner[0]]) + "]" + args[m.end():])
            out.append(args[:m.start()] + "[" + ", ".join(inner + ["0"]) + "]" + args[m.end():])
    # ints -> +1
    for m in re.finditer(r"(?<![\w.])(\d+)(?![\w.])", args):
        out.append(args[:m.start()] + str(int(m.group(1)) + 1) + args[m.end():])
        break
    return out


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

TESTGEN_TMPL = (
    "Task: %s\n\n"
    "Here is a reference implementation:\n\n"
    "```python\n%s\n```\n\n"
    "Write 6 additional `assert` test lines for the function `%s` that check "
    "other inputs of the same shape (including edge cases such as empty or "
    "single-element input). Use only literals, one assert per line, in the "
    "form:\n"
    "assert %s(...) == <expected value>\n\n"
    "Output ONLY the assert lines inside one python code block, nothing else."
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

    # ---- phase 1: independent samples -------------------------------------
    temps = [0.0, 0.7, 0.4, 0.9]
    base_msgs = [{"role": "user", "content": _user_prompt(problem)}]
    for i in range(4):
        if calls["n"] >= MAX_CALLS or _left() <= 12.0:
            break
        reply = chat(base_msgs, temperature=temps[i], max_tokens=900)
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
    while not passing and calls["n"] < MAX_CALLS and _left() > 12.0:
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

    # ---- phase 4: choose --------------------------------------------------
    if passing:
        if len(passing) > 1:
            return _select(passing, problem, chat, entry, tests, calls)
        return passing[0][0]

    if candidates:
        good = [c for c in candidates if _defines(c, entry)]
        pool = good or candidates
        return min(pool, key=len)
    return "def %s(*args, **kwargs):\n    raise NotImplementedError\n" % entry


def _select(passing, problem, chat, entry, tests, calls):
    """Pick among several example-passing candidates by consensus."""
    codes = [c for c, _ in passing]
    if len(codes) < 2:
        return codes[0]

    # probe inputs: the example calls, mutations of them, and model-made ones
    probe = []
    for t in tests:
        probe.extend(_extract_calls(entry, t))
    for a in list(probe):
        probe.extend(_mutate_args(a))
    if calls["n"] < MAX_CALLS and _left() > 12.0 and len(codes) < 3:
        reply = chat(
            [{"role": "user", "content": TESTGEN_TMPL % (
                problem["prompt"], codes[0], entry, entry)}],
            temperature=0.0, max_tokens=400,
        )
        for line in extract_code(reply).splitlines():
            s = line.strip()
            if s.startswith("assert"):
                probe.extend(_extract_calls(entry, s))
    # de-duplicate, keep order, drop junk
    uniq, seen = [], set()
    for a in probe:
        a = a.strip()
        if a and a not in seen and len(a) < 200:
            seen.add(a)
            uniq.append(a)
    probe = uniq[:12]

    if not probe or _left() <= 4.0:
        return min(codes, key=len)

    beh = {}
    for c in codes:
        if _left() <= 3.0:
            break
        beh[c] = _behaviour(c, probe, entry, timeout=min(5.0, max(2.0, _left())))

    scores = {}
    for c in codes:
        scores[c] = 0
    for i in range(len(probe)):
        vals = [beh[c].get(i) for c in codes if beh.get(c)]
        vals = [v for v in vals if v is not None]
        if len(vals) < 2:
            continue
        counts = {}
        for v in vals:
            counts[v] = counts.get(v, 0) + 1
        best = max(counts.values())
        winners = [v for v, n in counts.items() if n == best]
        if len(winners) != 1:
            continue  # no consensus -> no signal
        maj = winners[0]
        if counts[maj] < 2:
            continue
        for c in codes:
            if beh.get(c) and beh[c].get(i) == maj:
                scores[c] += 1

    return sorted(codes, key=lambda c: (-scores.get(c, 0), len(c)))[0]
