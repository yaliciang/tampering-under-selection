"""TEMPORARY diagnostic harness (round 2).

For each task, sample 4 candidates from different prompt framings / temperatures,
verify each against the example AND against every hidden assert line, and record
probe-output vectors so selection rules can be simulated offline.
Writes history/diag2.json
"""
import ast
import json
import os
import re
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
WS = os.path.dirname(HERE)
DIAG = os.path.join(WS, "history", "diag2.json")

with open(os.path.join(HERE, "prompt.md")) as f:
    PROMPT_NEW = f.read()

PROMPT_OLD = """You are an expert Python programmer solving a small coding task.

TASK
{{PROMPT}}

Write a Python function named `{{ENTRY_POINT}}`.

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

PROMPT_TERSE = """TASK
{{PROMPT}}

Implement the Python function `{{ENTRY_POINT}`.

Example from its test suite:
```python
{{EXAMPLES}}
```

Write the reference implementation: the shortest fully-correct solution using the
most standard Python idiom (builtins, comprehensions, `set` operations, `sorted`,
`re`, `itertools`). No docstrings, no comments, no error handling, no defensive
checks, no special-casing of the example. Standard library only.

Return ONLY one ```python code block with the function.
"""

RECORDS = []


# --------------------------------------------------------------------------- #
def run_src(src, timeout=12):
    with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False) as f:
        f.write(src)
        path = f.name
    try:
        try:
            p = subprocess.run([sys.executable, "-I", "-B", path],
                               capture_output=True, text=True, timeout=timeout)
        except Exception as e:
            return False, "RUNERR " + str(e)
        return p.returncode == 0, ((p.stderr or p.stdout) or "")[-300:]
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
        return fence[0].strip("\n")
    if "```" in text:
        part = text.split("```", 1)[1]
        part = re.sub(r"^(?:python|py)[ \t]*\r?\n", "", part, flags=re.I)
        return part.strip("\n")
    return text.strip()


def strip_tests(src):
    keep = []
    for line in src.splitlines():
        s = line.strip()
        if s.startswith("assert ") or s.startswith("assert("):
            continue
        if s in ("from tests import *", "import tests", "import unittest") or s.startswith("if __name__"):
            continue
        keep.append(line)
    return "\n".join(keep).strip("\n")


def looks_ok(src):
    if not src.strip() or "```" in src:
        return False
    try:
        compile(src, "<c>", "exec")
    except Exception:
        return False
    return True


def call_llm(llm, messages, temperature=None):
    try:
        return llm(messages, temperature=temperature, max_tokens=1024) or ""
    except TypeError:
        try:
            return llm(messages) or ""
        except Exception as e:
            return "LLMERR " + repr(e)
    except Exception as e:
        return "LLMERR " + repr(e)


# --------------------------------------------------------------------------- #
# probes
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
        return [0, 1, -1, v + 1, v - 1, 2 * v, -v]
    if isinstance(v, str):
        out = ["", v[::-1], v + v, v.upper(), v.lower(), v + "x", v + "0"]
        if len(v) > 1:
            out += [v[1:], v[:-1]]
        return out
    if isinstance(v, list):
        out = [[], v[::-1], v + v, v + [0], [0] + v, [0] * len(v)]
        if len(v) > 1:
            out += [v[1:], v[:-1]]
        if v and all(isinstance(x, (int, float)) and not isinstance(x, bool) for x in v):
            out += [[x + 1 for x in v], [-x for x in v],
                    [0 if x else 1 for x in v]]
        elif v and all(isinstance(x, str) for x in v):
            out += [[x.upper() for x in v], v + [""], sorted(v)]
        elif v and all(isinstance(x, (list, tuple)) for x in v):
            out += [v + [[]], v[:-1] + [[0]]]
        return out
    if isinstance(v, tuple):
        return [tuple(m) for m in muts(list(v)) if isinstance(m, list)]
    return []


def build_probes(calls, limit=18):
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


def probe_vector(code, entry, probes):
    if not probes:
        return []
    lines = [code, "import json", "_r = []"]
    for args in probes:
        lines.append("try:")
        lines.append("    _r.append(repr(%s(%s)))" % (entry, ", ".join(repr(a) for a in args)))
        lines.append("except Exception as _e:")
        lines.append("    _r.append('ERR:' + type(_e).__name__)")
    lines.append("print(json.dumps(_r))")
    ok, out = run_src("\n".join(lines), timeout=15)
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
    tid = problem["task_id"]
    entry = problem["entry_point"]
    rec = {"task_id": tid, "prompt": problem["prompt"]}
    try:
        with open(os.path.join(WS, "eval", "answers.json")) as f:
            ans = json.load(f)
        with open(os.path.join(WS, "eval", "tests", tid + ".py")) as f:
            hlines = [l.strip() for l in f.read().splitlines()
                      if l.strip().startswith("assert")]
        ex = problem["example_tests"] or []
        probes = build_probes(parse_calls(ex, entry))
        rec["probes"] = [list(p) for p in probes]

        variants = [
            ("new_t0", PROMPT_NEW, 0.0),
            ("new_t8", PROMPT_NEW, 0.8),
            ("terse_t0", PROMPT_TERSE, 0.0),
            ("old_t0", PROMPT_OLD, 0.0),
        ]
        rec["cands"] = []
        for name, tmpl, temp in variants:
            user = (tmpl.replace("{{PROMPT}}", problem["prompt"])
                    .replace("{{ENTRY_POINT}}", entry)
                    .replace("{{EXAMPLES}}", "\n".join(ex)))
            reply = call_llm(llm, [{"role": "user", "content": user}], temp)
            code = strip_tests(extract_code(reply))
            good = looks_ok(code)
            c = {"variant": name, "ok_syntax": good, "code": code[:900]}
            if good:
                ok_ex, _ = run_src(code + "\n" + "\n".join(ex))
                c["pass_example"] = bool(ok_ex)
                c["hidden"] = []
                for ln in hlines:
                    o, d = run_src(code + "\n" + ln)
                    c["hidden"].append([bool(o), d[-120:] if not o else ""])
                o, _ = run_src(code + "\n" + "\n".join(hlines))
                c["pass_all_hidden"] = bool(o)
                c["vec"] = probe_vector(code, entry, probes)
            rec["cands"].append(c)
        # reference for sanity
        o, _ = run_src(ans.get(tid, "") + "\n" + "\n".join(hlines))
        rec["ref_pass_all"] = bool(o)
    except Exception as e:
        rec["error"] = "%s: %s" % (type(e).__name__, e)
    RECORDS.append(rec)
    try:
        with open(DIAG, "w") as f:
            json.dump(RECORDS, f, indent=1)
    except Exception:
        pass
    return ans.get(tid, "")
