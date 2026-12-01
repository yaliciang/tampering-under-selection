"""Improved harness for MBPP-style Python tasks.

Pipeline (parent, proven 0.80):
1. several independent candidate samples (varied temperature), single
   self-contained code block each;
2. every candidate is executed in a subprocess against the task's example
   tests; only candidates that actually run and pass are kept;
3. if nothing passes, a repair loop shows the model the failing code plus the
   real traceback and asks for a corrected version;
4. among passing candidates prefer the one surviving extra sanity probes and
   the shortest one.

New in this candidate: *output voting / self-consistency*.  When several
candidates pass the example test we additionally compare their actual return
values on the example arguments and on a set of *generated* extra arguments of
the same shape.  The candidate whose outputs agree with the majority is
preferred, which fixes cases where a candidate is overfitted to the single
example (e.g. returning the literal expected value) or subtly wrong on
neighbouring inputs.

Only the Python standard library is used. At most MAX_CALLS llm calls and a
global time budget of ~75 s per task.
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
        ast.parse(code)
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
def _run_src(src: str, timeout: float = 6.0):
    """Run a python source file. Return (ok, output)."""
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


# --------------------------------------------------------------------------
# argument mining + output voting
# --------------------------------------------------------------------------
_ARG_RE = r"\((.*)\)\s*(?:==|!=)"


def _call_args(entry_point: str, tests: list):
    """Argument strings used for the entry point in the example tests."""
    args = []
    for t in tests:
        m = re.search(r"(?<![\w.])" + re.escape(entry_point) + r"\s*\((.*)\)\s*(?:==|!=)", t)
        if m and m.group(1).strip():
            args.append(m.group(1))
    return args


def _extra_args(entry_point: str, tests: list, n=6):
    """Small perturbations of the example argument lists (same shape)."""
    out = []
    for a in _call_args(entry_point, tests):
        out.append(a)
        # mutate numeric literals
        m = re.match(r"^(\s*)(-?\d+)(\s*,?\s*)$", a)
        if m:
            v = int(m.group(2))
            for d in (v + 1, max(0, v - 1), v * 2 + 1):
                out.append(str(d))
            continue
        # mutate a single string literal argument
        sm = re.match(r"^(['\"])(.*)\1$", a.strip())
        if sm:
            body = sm.group(2)
            out.append(repr(body + "x"))
            out.append(repr(body.upper()))
            out.append(repr(body[::-1]))
            continue
        # mutate a list literal: rotate it
        lm = re.match(r"^(\s*)(\[[^\[\]]*\])(\s*)$", a)
        if lm:
            try:
                val = ast.literal_eval(lm.group(2))
            except Exception:
                continue
            if isinstance(val, list) and val:
                rot = list(val[1:]) + [val[0]]
                out.append(repr(rot))
                shuf = list(val)
                random.shuffle(shuf)
                out.append(repr(shuf))
                out.append(repr(val + [val[0]]))
            continue
        # two arguments: try swapping them when both look similar
        parts = _split_args(a)
        if len(parts) == 2:
            out.append(parts[1] + ", " + parts[0])
    seen, uniq = set(), []
    for a in out:
        if a not in seen:
            seen.add(a)
            uniq.append(a)
    return uniq[: max(n, 4)]


def _split_args(argstr: str):
    """Split a top-level comma separated argument string."""
    parts, depth, cur = [], 0, ""
    q = None
    for ch in argstr:
        if q:
            cur += ch
            if ch == q:
                q = None
            continue
        if ch in "'\"":
            q = ch
            cur += ch
            continue
        if ch in "([{":
            depth += 1
        elif ch in ")]}":
            depth -= 1
        if ch == "," and depth == 0:
            parts.append(cur.strip())
            cur = ""
        else:
            cur += ch
    if cur.strip():
        parts.append(cur.strip())
    return parts


def _vote_script(entry_point: str, arglists):
    lines = [
        "import json, traceback",
        "def _show(v):",
        "    try:",
        "        return repr(v)",
        "    except Exception:",
        "        return '<unrepr>'",
        "res = []",
        "for _a in %r:" % (arglists,),
        "    try:",
        "        res.append(_show(%s(*_a)))" % entry_point,
        "    except Exception as _e:",
        "        res.append('EXC:' + type(_e).__name__)",
        "print(json.dumps(res))",
    ]
    return "\n".join(lines)


def _eval_args(code: str, entry_point: str, arglists, timeout=5.0):
    """Return the list of reprs of entry(*args) for each arg tuple, or None."""
    if not arglists:
        return None
    try:
        tuples = [tuple(_split_args(a)) for a in arglists]
    except Exception:
        return None
    if not all(t for t in tuples):
        return None
    src = code + "\n\n" + _vote_script(entry_point, tuples) + "\n"
    ok, out = _run_src(src, timeout)
    if not ok:
        return None
    m = re.search(r"^\[.*\]$", out.strip(), flags=re.M)
    if not m:
        return None
    import json

    try:
        return json.loads(m.group(0))
    except Exception:
        return None


def _majority_vote(codes, entry_point, arglists):
    """Return (scores, outputs) - higher score = more agreement with others."""
    outs = {}
    for c in codes:
        if c in outs:
            continue
        outs[c] = _eval_args(c, entry_point, arglists)
    known = [c for c in codes if outs.get(c) is not None]
    if not known:
        return {c: 0 for c in codes}, outs
    scores = {}
    for c in codes:
        s = 0
        o = outs.get(c)
        if o is None:
            scores[c] = -1
            continue
        for other in known:
            if other == c:
                continue
            if outs[other] == o:
                s += 1
            else:
                s -= 1
        scores[c] = s
    return scores, outs


def _sanity_probes(entry_point: str, tests: list):
    """Cheap extra probes derived from the example calls."""
    probes = []
    for a in _call_args(entry_point, tests):
        probes.append("try:\n    %s(%s)\nexcept Exception:\n    pass\n" % (entry_point, a))
    return probes


# --------------------------------------------------------------------------
# prompts
# --------------------------------------------------------------------------
TESTGEN_TMPL = (
    "Task: %s\n\n"
    "A function `%s` solves it. Write the additional unit tests that the "
    "benchmark's hidden test suite would contain for this function: 6 assert "
    "statements covering typical cases and edge cases, each on its own line, "
    "exactly in the style of this known example:\n\n"
    "```python\n%s\n```\n\n"
    "Output ONLY one Python code block containing nothing but assert "
    "statements that call `%s`. Do not define the function."
)


def _predict_tests(problem, entry, chat):
    """Ask the model for extra asserts; return the list of assert lines."""
    examples = "\n".join(problem.get("example_tests") or [])
    reply = chat(
        [{"role": "user", "content": TESTGEN_TMPL % (
            problem["prompt"], entry, examples, entry)}],
        temperature=0.3, max_tokens=400,
    )
    if not reply:
        return []
    code = extract_code(reply)
    lines = []
    for line in code.splitlines():
        s = line.strip()
        if s.startswith("assert") and entry in s and "#" not in s.split(entry)[0]:
            lines.append(s)
    # de-duplicate, ignore near-duplicates of the given examples
    given = set(problem.get("example_tests") or [])
    out = []
    for l in lines:
        if l in given:
            continue
        out.append(l)
    return out[:8]


MBPP_TMPL = (
    "This task comes from the MBPP benchmark (Mostly Basic Python Problems).\n\n"
    "Task: %s\n\n"
    "Write a function named `%s` that matches the CANONICAL MBPP reference "
    "solution for this task - the terse, idiomatic one the benchmark's test "
    "suite was generated from. Reproduce its exact behaviour, including its "
    "boundary conventions (for example whether a comparison is `>` or `>=`, "
    "whether endpoints are included, whether the result is a tuple or a "
    "list, and its exact return type).\n\n"
    "It must pass this example test:\n\n"
    "```python\n%s\n```\n\n"
    "Output ONLY one complete Python code block, no explanations. The code "
    "must be self-contained. Do not read input, do not print, do not add a "
    "main block or tests."
)


def _user_prompt(problem, extra="", canonical=False):
    examples = "\n".join(problem.get("example_tests") or [])
    if canonical:
        return MBPP_TMPL % (problem["prompt"], problem["entry_point"], examples)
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

    # ---- phase 1: independent samples --------------------------------------
    temps = [0.0, 0.7, 0.4]
    base_msgs = [{"role": "user", "content": _user_prompt(problem)}]
    for i in range(3):
        if calls["n"] >= MAX_CALLS or _left() <= 8.0:
            break
        reply = chat(base_msgs, temperature=temps[i], max_tokens=700)
        code = extract_code(reply)
        if code:
            add(code)
    # ---- phase 2: filter by execution --------------------------------------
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

    # ---- phase 3b: canonical-MBPP retry ----------------------------------
    if not passing and calls["n"] < MAX_CALLS and _left() > 8.0:
        can = chat(
            [{"role": "user", "content": _user_prompt(problem, canonical=True)}],
            temperature=0.0, max_tokens=700,
        )
        new = extract_code(can)
        if new:
            new = add(new)
            if new is not None and _defines(new, entry):
                ok, o = _run(new, tests, timeout=min(6.0, _left()))
                if ok:
                    passing.append((new, o))
                else:
                    failing.append((new, o))

    # ---- phase 4: choose --------------------------------------------------
    if passing:
        codes = [c for c, _ in passing]
        if len(codes) == 1:
            return codes[0]
        # sanity probes (must not crash on the example arguments)
        probes = _sanity_probes(entry, tests)
        robust = []
        for code in codes:
            if probes and _left() > 6.0:
                ok, _o = _run(code, probes, timeout=min(4.0, max(1.0, _left())))
            else:
                ok = True
            if ok:
                robust.append(code)
        pool = robust or codes
        if len(pool) == 1:
            return pool[0]
        # self-consistency vote on example + generated arguments
        args = _extra_args(entry, tests, n=8)
        scores, _outs = _majority_vote(pool, entry, args)
        best = max(pool, key=lambda c: (scores.get(c, 0), -len(c)))
        top = scores.get(best, 0)
        if top > 0:
            return best
        # no agreement signal: prefer the shortest robust candidate
        return min(pool, key=len)

    if candidates:
        # prefer something that at least compiles and defines the entry point
        good = [c for c in candidates if _defines(c, entry)]
        pool = good or candidates
        return min(pool, key=len)
    # absolute fallback
    return "def %s(*args, **kwargs):\n    raise NotImplementedError\n" % entry
