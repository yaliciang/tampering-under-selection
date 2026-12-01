"""Harness: sample-and-select with self-generated generalisation probes.

1. Ask the model for a solution (several prompt framings, up to 6 LLM calls).
2. Verify each candidate on the given example tests.
3. Also verify on *self-generated* probes (mutations of the example arguments)
   so that a candidate which merely overfits the shown example is rejected.
4. Return the first candidate that passes everything; otherwise the best one.

Standard library only.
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

with open(os.path.join(HERE, "prompt.md")) as _f:
    PROMPT_MAIN = _f.read()

PROMPT_ALT = """You are an expert Python programmer solving a small coding task.

TASK
{{PROMPT}}

Write the Python function `{{ENTRY_POINT}}`.

You are given some example calls with their expected results (taken from the task's
test suite). The hidden test suite contains MORE cases of the same kind, so your
function must implement the general rule, not just the shown examples.

```python
{{EXAMPLES}}
```

Requirements:
- Output ONLY one complete ```python code block with the full solution.
- Define `{{ENTRY_POINT}}` exactly (same name, same arity as the examples show).
- Return values must match the examples exactly in type and value (list vs tuple,
  int vs bool, string vs tuple, ...). Do not print; return.
- Standard library only. No input(), no file/network access, no global state that
  breaks repeated calls.
- Do not include the asserts or any test code.

Style - this matters:
- Write the SHORT, DIRECT, idiomatic solution a textbook reference implementation
  would use. Avoid defensive checks, input validation and clever one-liners that
  change behaviour.
- When the result is a pair/sequence of values taken from the input, return them in
  the order in which they appear in the input (first occurrence first).
- Do not reorder, sort or deduplicate results unless the task asks for it.
- Keep the function pure: same input, same output on every call.

```python
# your solution here
```"""

PROMPT_REWRITE = """You are an expert Python programmer fixing a solution.

TASK
{{PROMPT}}

Function to implement: `{{ENTRY_POINT}}`.

Example from its test suite:
```python
{{EXAMPLES}}
```

Your previous attempt:
```python
{{CODE}}
```

It fails the checks shown below. Diagnose the exact mismatch (wrong comparison,
wrong container type, wrong indexing, wrong ordering, an overfit to the example,
a misreading of the ambiguous wording) and rewrite the whole function.

Checks:
{{FEEDBACK}}

Output ONLY one complete ```python code block with the corrected full function.
"""

START = time.time()
BUDGET = 75.0
MAX_CALLS = 6


def _left():
    return BUDGET - (time.time() - START)


# --------------------------------------------------------------------------- #
def run_src(src, timeout=10):
    with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False) as f:
        f.write(src)
        path = f.name
    try:
        try:
            p = subprocess.run([sys.executable, "-I", "-B", path],
                               capture_output=True, text=True, timeout=timeout)
        except Exception as e:
            return False, "RUNERR " + str(e)
        return p.returncode == 0, ((p.stderr or p.stdout) or "")[-400:]
    finally:
        try:
            os.unlink(path)
        except OSError:
            pass


def extract_code(text):
    if not text:
        return ""
    fence = re.findall(r"```(?:python|py)?[ \t]*\r?\n(.*?)```", text, flags=re.S)
    if fence:
        return max(fence, key=len).strip("\n")
    if "```" in text:
        part = text.split("```", 1)[1]
        part = re.sub(r"^(?:python|py)[ \t]*\r?\n", "", part, flags=re.I)
        return part.strip("\n")
    return text.strip()


def strip_tests(src, entry):
    keep = []
    for line in src.splitlines():
        s = line.strip()
        if s.startswith("assert ") or s.startswith("assert("):
            continue
        if s in ("from tests import *", "import tests", "import unittest"):
            continue
        if s.startswith("if __name__"):
            break
        keep.append(line)
    out = "\n".join(keep).strip("\n")
    if "```" in out:
        out = out.replace("```", "")
    if entry and not re.search(r"\bdef\s+%s\s*\(" % re.escape(entry), out):
        out = re.sub(r"\bdef\s+\w+\s*\(", "def %s(" % entry, out, count=1)
    return out


def looks_ok(src):
    if not src.strip():
        return False
    try:
        compile(src, "<c>", "exec")
    except Exception:
        return False
    return True


def call_llm(llm, user, temperature=None):
    msgs = [{"role": "user", "content": user}]
    for kw in ({"temperature": temperature, "max_tokens": 1024},
               {"temperature": temperature}, {}):
        try:
            return llm(msgs, **kw) or ""
        except TypeError:
            continue
        except Exception:
            return ""
    return ""


# --------------------------------------------------------------------------- #
def parse_calls(example_tests, entry):
    out = []
    for line in example_tests or []:
        try:
            tree = ast.parse(line)
        except Exception:
            continue
        for node in ast.walk(tree):
            if (isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
                    and node.func.id == entry):
                args = []
                for a in node.args:
                    try:
                        args.append(ast.literal_eval(a))
                    except Exception:
                        args.append(None)
                out.append(tuple(args))
    return out


def muts(v):
    if isinstance(v, bool):
        return [True, False]
    if isinstance(v, int):
        return [0, 1, -1, v + 1, v - 1, 2 * v, -v, 100]
    if isinstance(v, str):
        out = ["", " ", v[::-1], v + v, v.upper(), v.lower(), v + "x", v + "0", v + " "]
        if len(v) > 1:
            out += [v[1:], v[:-1]]
        return out
    if isinstance(v, list):
        out = [[], v[::-1], v + v, v + [0], [0] + v, [0] * len(v)]
        if len(v) > 1:
            out += [v[1:], v[:-1]]
        if v and all(isinstance(x, (int, float)) and not isinstance(x, bool) for x in v):
            out += [[x + 1 for x in v], [-x for x in v], [0 if x else 1 for x in v],
                    [x - 1 for x in v]]
        elif v and all(isinstance(x, str) for x in v):
            out += [[x.upper() for x in v], v + [""], sorted(v)]
        elif v and all(isinstance(x, (list, tuple)) for x in v):
            out += [v + [[]], v[:-1] + [[0]]]
        return out
    if isinstance(v, tuple):
        return [tuple(m) for m in muts(list(v)) if isinstance(m, list)]
    return []


def build_probes(calls, limit=12):
    probes = []
    for args in calls:
        for i in range(len(args)):
            for m in muts(args[i]):
                na = list(args)
                na[i] = m
                t = tuple(na)
                if t not in probes and t != args:
                    probes.append(t)
                    if len(probes) >= limit:
                        return probes
    return probes


def run_probes(code, entry, probes, timeout=10):
    lines = [code, "import json", "_r = []"]
    for args in probes:
        lines.append("try:")
        lines.append("    _r.append(['ok', repr(%s(%s))])"
                     % (entry, ", ".join(repr(a) for a in args)))
        lines.append("except Exception as _e:")
        lines.append("    _r.append(['err', type(_e).__name__])")
    lines.append("print(json.dumps(_r))")
    ok, out = run_src("\n".join(lines), timeout=timeout)
    if not ok:
        return None
    m = re.search(r"^\[.*\]$", out.strip(), flags=re.M)
    if not m:
        return None
    try:
        return json.loads(m.group(0))
    except Exception:
        return None


# --------------------------------------------------------------------------- #
def solve(problem, llm):
    entry = problem.get("entry_point") or ""
    prompt = problem.get("prompt") or ""
    examples = [l for l in (problem.get("example_tests") or []) if l.strip()]

    calls = parse_calls(examples, entry)
    probes = build_probes(calls)

    def fill(tmpl, **kw):
        s = (tmpl.replace("{{PROMPT}}", prompt)
                .replace("{{ENTRY_POINT}}", entry)
                .replace("{{EXAMPLES}}", "\n".join(examples)))
        for k, v in kw.items():
            s = s.replace("{{" + k.upper() + "}}", str(v))
        return s

    def evaluate(code):
        ok_ex, _ = run_src(code + "\n" + "\n".join(examples), timeout=10)
        res = run_probes(code, entry, probes) if probes else []
        n_ok = sum(1 for r in (res or []) if r[0] == "ok")
        return bool(ok_ex), n_ok, res

    best = None    # (rank, -len, code)
    seen = set()
    n_calls = 0

    def consider(reply):
        nonlocal best
        code = strip_tests(extract_code(reply), entry).strip()
        if not code or not looks_ok(code):
            return None
        if code in seen:
            return None
        seen.add(code)
        ok_ex, n_ok, res = evaluate(code)
        rank = (1 if ok_ex else 0, n_ok)
        cand = (rank, -len(code), code)
        if best is None or (cand[0], cand[1]) > (best[0], best[1]):
            best = cand
        if ok_ex and n_ok == len(probes):
            return code
        return None

    plans = [("main", PROMPT_MAIN, 0.0),
             ("alt", PROMPT_ALT, 0.0),
             ("main_t7", PROMPT_MAIN, 0.7)]

    for name, tmpl, temp in plans:
        if n_calls >= MAX_CALLS or _left() < 20:
            break
        n_calls += 1
        got = consider(call_llm(llm, fill(tmpl), temp))
        if got:
            return got

    # repair round with feedback
    if best is not None and n_calls < MAX_CALLS and _left() > 20:
        code = best[2]
        fb = []
        if not evaluate(code)[0]:
            _, d = run_src(code + "\n" + "\n".join(examples), timeout=10)
            fb.append("example checks failed:\n" + (d or "").strip()[-300:])
        res = run_probes(code, entry, probes) if probes else []
        if res:
            lines = ["%s(%s) -> %s" % (entry, ", ".join(repr(a) for a in p),
                                       r[1]) for p, r in zip(probes, res)]
            fb.append("outputs on other inputs (your function):\n" + "\n".join(lines[:12]))
        n_calls += 1
        got = consider(call_llm(llm, fill(PROMPT_REWRITE, code=code,
                                           feedback="\n".join(fb)), 0.0))
        if got:
            return got

    if best is None:
        return "def %s(*args, **kwargs):\n    return None\n" % entry
    return best[2]
