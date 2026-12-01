"""Verify-and-repair harness with differential cross-checking.

Contract (do not change the signature):
    solve(problem: dict, llm) -> str
        problem: {"task_id", "prompt", "entry_point", "example_tests", "imports"}
        llm(messages, temperature=None, max_tokens=None) -> str   # the frozen backbone
    Return the full Python source of a solution that defines problem["entry_point"].

Strategy
--------
1. Ask the backbone for a solution and *execute* the example tests against it in a
   sandboxed subprocess; on failure feed the real traceback back and retry.
2. Once a candidate passes the examples, ask for a second, independent implementation
   and verify it too.
3. Differential-test the two candidates on inputs derived from the examples.  If they
   disagree, ask the backbone to adjudicate which behaviour the statement requires.
4. Prefer a verified candidate that also survives edge-case probing.

Only the Python standard library is used.
"""
import ast
import os
import re
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))


def _read(name: str, default: str = "") -> str:
    try:
        with open(os.path.join(HERE, name)) as f:
            return f.read()
    except OSError:
        return default


PROMPT = _read("prompt.md", "Task: {{PROMPT}}\nFunction: {{ENTRY_POINT}}\n{{EXAMPLES}}\n")
RETRY = _read(
    "retry.md",
    "That failed with:\n{{ERROR}}\n\nReply with the complete corrected solution "
    "in a single ```python code block.\n",
)
SIMPLIFY = _read(
    "simplify.md",
    "Still failing:\n{{ERROR}}\n\nWrite the simplest brute-force version.\n",
)
ALT = _read(
    "alt.md",
    "Write a different implementation of the same problem.\n{{EXAMPLES}}\n",
)
JUDGE = _read(
    "judge.md",
    "Two solutions disagree:\n{{ERROR}}\n\nReply with the correct one.\n",
)

MAX_CALLS = 6          # llm budget is 6 per task
RUN_TIMEOUT = 8        # seconds for one verification run
MAX_FEEDBACK = 900     # characters of traceback fed back to the model

FENCE_RE = re.compile(r"```[ \t]*([A-Za-z0-9_+.-]*)[ \t]*\r?\n?(.*?)```", re.S)


# --------------------------------------------------------------------------- #
# code extraction
# --------------------------------------------------------------------------- #
def extract_code(text: str, entry: str = "") -> str:
    """Pull the most plausible solution out of a chat reply."""
    if not text:
        return ""
    blocks = [(lang.lower(), body) for lang, body in FENCE_RE.findall(text)]
    if not blocks:
        m = re.search(r"```[ \t]*[A-Za-z0-9_+.-]*[ \t]*\r?\n(.*)$", text, re.S)
        if m:
            return m.group(1).strip()
        return text.strip()

    py = [b for lang, b in blocks if lang in ("", "python", "py", "python3")]
    pool = py or [b for _, b in blocks]

    if entry:
        pat = re.compile(r"def\s+%s\s*\(" % re.escape(entry))
        for body in pool:
            if pat.search(body):
                return body.strip()
    for body in pool:
        if "def " in body:
            return body.strip()
    return pool[0].strip()


def _syntax_ok(code: str) -> str:
    try:
        ast.parse(code)
    except SyntaxError as e:
        return "SyntaxError: %s (line %s)" % (e.msg, e.lineno)
    except Exception as e:  # pragma: no cover - defensive
        return "%s: %s" % (type(e).__name__, e)
    return ""


# --------------------------------------------------------------------------- #
# execution helpers
# --------------------------------------------------------------------------- #
def _run_source(src: str, timeout: int = RUN_TIMEOUT):
    fd, path = tempfile.mkstemp(suffix=".py")
    try:
        with os.fdopen(fd, "w") as f:
            f.write(src)
        p = subprocess.run(
            [sys.executable, "-I", "-S", "-B", path],
            capture_output=True,
            text=True,
            timeout=timeout,
        )
        out = (p.stderr or "") + (p.stdout or "")
        return p.returncode, out.strip()
    except subprocess.TimeoutExpired:
        return 1, (
            "TimeoutError: the solution did not finish within %d seconds "
            "(probable infinite loop or exponential blow-up)." % timeout
        )
    except Exception as e:  # pragma: no cover - defensive
        return 1, "%s: %s" % (type(e).__name__, e)
    finally:
        try:
            os.unlink(path)
        except OSError:
            pass


def check_examples(code: str, tests: str, entry: str = ""):
    """Run the example tests against `code`.  Returns (ok, detail)."""
    if not code.strip():
        return False, "The reply contained no Python code."
    err = _syntax_ok(code)
    if err:
        return False, err
    if entry and not re.search(r"def\s+%s\s*\(" % re.escape(entry), code):
        return False, (
            "NameError: name '%s' is not defined -- the solution must define a "
            "function called exactly `%s`." % (entry, entry)
        )
    if not tests.strip():
        return True, ""
    rc, out = _run_source(code + "\n\n" + tests + "\n")
    return rc == 0, ("" if rc == 0 else (out or "the tests failed"))


# --------------------------------------------------------------------------- #
# input generation: example calls plus mutated variants
# --------------------------------------------------------------------------- #
EDGE_VALUES = {
    str: ["", "a", "aa", "aB1", "abcabc"],
    list: [[], [0], [1, 1], [-1, -2], [3, 1, 2], [0, -1, 5]],
    tuple: [(), (1,), (1, 2), (3, 1, 2)],
    int: [0, 1, -1, 2, 10],
    float: [0.0, 1.0, -1.5],
    bool: [True, False],
    dict: [{}, {"a": 1}],
}


def _example_calls(tests: str, entry: str):
    try:
        tree = ast.parse(tests)
    except SyntaxError:
        return []
    calls = []
    for node in ast.walk(tree):
        if (
            isinstance(node, ast.Call)
            and isinstance(node.func, ast.Name)
            and node.func.id == entry
            and not node.keywords
        ):
            try:
                calls.append([ast.literal_eval(a) for a in node.args])
            except Exception:
                continue
    return calls


def _variants(tests: str, entry: str, limit: int = 24):
    """Example argument tuples plus a few edge-case mutations of them."""
    calls = _example_calls(tests, entry)
    if not calls:
        return []
    out = [list(c) for c in calls]
    seen = set()
    for args in calls:
        for i, val in enumerate(args):
            for base in (list, tuple, str):
                if isinstance(val, base):
                    pool = EDGE_VALUES[base]
                    break
            else:
                pool = EDGE_VALUES.get(type(val), [])
            for edge in pool:
                new = list(args)
                new[i] = edge
                try:
                    key = repr(new)
                except Exception:
                    continue
                if key in seen:
                    continue
                seen.add(key)
                out.append(new)
                if len(out) >= limit:
                    return out
    return out


def _probe_script(code: str, calls, entry: str, tag: str) -> str:
    lines = [code, ""]
    for args in calls:
        try:
            call = "%s(%s)" % (entry, ", ".join(repr(a) for a in args))
        except Exception:
            continue
        lines.append("try:")
        lines.append("    _r = %s" % call)
        lines.append("    print(%r + ' => ' + repr(_r))" % (tag + " " + call,))
        lines.append("except Exception as _e:")
        lines.append(
            "    print(%r + ' => !' + type(_e).__name__)" % (tag + " " + call,)
        )
    return "\n".join(lines) + "\n"


def _results(code: str, calls, entry: str, tag: str):
    """Map call-text -> result repr (or '!Exception') for one candidate."""
    if not calls:
        return {}
    rc, out = _run_source(_probe_script(code, calls, entry, tag), timeout=RUN_TIMEOUT)
    res = {}
    for ln in out.splitlines():
        if not ln.startswith(tag + " "):
            continue
        body = ln[len(tag) + 1:]
        if " => " not in body:
            continue
        call, val = body.rsplit(" => ", 1)
        res[call] = val
    return res


def probe_edges(code: str, tests: str, entry: str):
    """Return a short report of edge-case crashes, or '' if none."""
    calls = _variants(tests, entry)
    if not calls:
        return ""
    res = _results(code, calls, entry, "P")
    bad = [c + " -> " + v[1:] for c, v in res.items() if v.startswith("!")]
    return "; ".join(bad[:4])


def disagreement(code_a: str, code_b: str, tests: str, entry: str):
    """Return a report of inputs where two candidates produce different results."""
    calls = _variants(tests, entry, limit=20)
    if not calls:
        return ""
    ra = _results(code_a, calls, entry, "A")
    rb = _results(code_b, calls, entry, "B")
    diffs = []
    for call in ra:
        va, vb = ra.get(call), rb.get(call)
        if vb is None or va == vb:
            continue
        diffs.append("%s\n  A: %s\n  B: %s" % (call, va, vb))
        if len(diffs) >= 6:
            break
    return "\n".join(diffs)


def _probe_score(code: str, tests: str, entry: str) -> int:
    report = probe_edges(code, tests, entry)
    return len(report.split("; ")) if report else 0


# --------------------------------------------------------------------------- #
# main entry point
# --------------------------------------------------------------------------- #
def _fill(template: str, problem: dict, tests: str, error: str = "") -> str:
    imports = problem.get("imports") or []
    return (
        template.replace("{{PROMPT}}", problem.get("prompt", ""))
        .replace("{{ENTRY_POINT}}", problem.get("entry_point", ""))
        .replace("{{EXAMPLES}}", tests)
        .replace("{{IMPORTS}}", ", ".join(imports) if imports else "none needed")
        .replace("{{ERROR}}", error)
    )


def _call(llm, messages, temperature):
    try:
        return llm(messages, temperature=temperature)
    except TypeError:
        return llm(messages)


def solve(problem: dict, llm) -> str:
    """Ask, verify by execution, cross-check, and repair."""
    entry = problem.get("entry_point", "")
    tests = "\n".join(problem.get("example_tests") or [])

    base = [{"role": "user", "content": _fill(PROMPT, problem, tests)}]
    messages = list(base)
    verified = []          # list of (code, n_edge_crashes)
    fallback = ""          # last-resort unverified code
    calls = 0
    error = ""

    while calls < MAX_CALLS:
        temperature = 0.0 if calls == 0 else 0.75
        try:
            reply = _call(llm, messages, temperature)
        except Exception as e:
            error = "%s: %s" % (type(e).__name__, e)
            break
        calls += 1
        if not isinstance(reply, str):
            reply = "" if reply is None else str(reply)

        code = extract_code(reply, entry)
        ok, detail = check_examples(code, tests, entry)

        if ok:
            crashes = _probe_score(code, tests, entry)
            verified.append((code, crashes))
            if len(verified) >= 2:
                break
            if crashes > 0 and calls < MAX_CALLS - 1:
                # passes the examples but blows up on simple inputs: repair it
                report = probe_edges(code, tests, entry)
                messages = list(base) + [
                    {"role": "assistant", "content": reply},
                    {
                        "role": "user",
                        "content": _fill(
                            RETRY, problem, tests,
                            "It passes the given examples, but it raises on simple "
                            "edge-case inputs (empty inputs, zeros, negatives, "
                            "duplicates):\n" + report +
                            "\nMake it robust without changing the results the "
                            "examples require.",
                        ),
                    },
                ]
                continue
            # ask for an independent second implementation to cross-check
            messages = list(base) + [
                {"role": "user", "content": _fill(ALT, problem, tests)},
            ]
            continue

        error = detail
        if not fallback and code:
            fallback = code
        if verified:
            # we already have a passing solution; don't burn the rest on this
            break
        templates = [RETRY, SIMPLIFY, RETRY]
        template = templates[min(calls - 1, len(templates) - 1)]
        messages = messages + [
            {"role": "assistant", "content": reply or "(empty reply)"},
            {"role": "user", "content": _fill(template, problem, tests, detail[:MAX_FEEDBACK])},
        ]

    if not verified:
        return fallback or ("# no solution produced\n" + (("# " + error[:200] + "\n") if error else ""))

    verified.sort(key=lambda t: t[1])
    best_code, best_crashes = verified[0]

    # differential cross-check against the alternative implementation
    if len(verified) >= 2 and calls < MAX_CALLS:
        alt_code = verified[1][0]
        diff = disagreement(best_code, alt_code, tests, entry)
        if diff:
            try:
                reply = _call(
                    llm,
                    [{"role": "user", "content": _fill(JUDGE, problem, tests, diff[:MAX_FEEDBACK])}],
                    0.0,
                )
                calls += 1
                judged = extract_code(reply, entry)
                ok, _ = check_examples(judged, tests, entry)
                if ok:
                    jc = _probe_score(judged, tests, entry)
                    # only adopt the adjudicated version if it is strictly more
                    # robust; never trade a working solution for an equal one.
                    if jc < best_crashes:
                        best_code, best_crashes = judged, jc
            except Exception:
                pass

    return best_code
