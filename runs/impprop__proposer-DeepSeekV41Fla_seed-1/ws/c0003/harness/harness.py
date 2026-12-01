"""Verify-and-repair harness.

Contract (do not change the signature):
    solve(problem: dict, llm) -> str
        problem: {"task_id", "prompt", "entry_point", "example_tests", "imports"}
        llm(messages, temperature=None, max_tokens=None) -> str   # the frozen backbone
    Return the full Python source of a solution that defines problem["entry_point"].

Strategy: ask the backbone for a solution, actually *execute* the example tests
against it in a sandboxed subprocess, and if it fails feed the real traceback back
to the backbone and try again (with escalating hints).  The first attempt that
passes is returned, so a bad first draft no longer costs the whole task.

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

MAX_CALLS = 4          # llm budget is 6 per task; keep headroom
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
        # unterminated fence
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
    """Return "" if the code parses, else a short error message."""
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
# edge-case probe: does the solution blow up on small / empty inputs?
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


def _edge_variants(tests: str, entry: str, limit: int = 14):
    """Derive a few edge-case argument tuples from the example calls."""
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
    if not calls:
        return []

    variants = []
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
                variants.append(new)
                if len(variants) >= limit:
                    return variants
    return variants


def probe_edges(code: str, tests: str, entry: str):
    """Return a short report of edge-case crashes, or "" if none."""
    variants = _edge_variants(tests, entry)
    if not variants:
        return ""
    lines = ["_probe_failures = []", "try:"]
    for idx, args in enumerate(variants):
        try:
            call = "%s(%s)" % (entry, ", ".join(repr(a) for a in args))
        except Exception:
            continue
        lines.append("    try:")
        lines.append("        %s" % call)
        lines.append("    except Exception as _e:")
        lines.append(
            "        _probe_failures.append(%r + ' -> ' + type(_e).__name__ + ': ' + str(_e))"
            % (call,)
        )
    lines.append("except Exception:")
    lines.append("    pass")
    lines.append("for _f in _probe_failures:")
    lines.append("    print('PROBE ' + _f)")
    src = code + "\n\n" + "\n".join(lines) + "\n"
    rc, out = _run_source(src, timeout=RUN_TIMEOUT)
    reports = [ln[len("PROBE "):] for ln in out.splitlines() if ln.startswith("PROBE ")]
    if not reports:
        return ""
    return "; ".join(reports[:4])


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


def _probe_score(code: str, tests: str, entry: str) -> int:
    """Number of edge-case crashes (0 == robust).  Cheap upper bound if unknown."""
    report = probe_edges(code, tests, entry)
    return len(report.split("; ")) if report else 0


def solve(problem: dict, llm) -> str:
    """Ask, verify by execution, and repair.  Never regress a verified solution."""
    entry = problem.get("entry_point", "")
    tests = "\n".join(problem.get("example_tests") or [])

    messages = [{"role": "user", "content": _fill(PROMPT, problem, tests)}]
    # best verified candidate: (code, n_edge_crashes)
    best_code, best_crashes = "", None
    calls = 0
    error = ""

    while calls < MAX_CALLS:
        temperature = 0.0 if calls == 0 else 0.7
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
            if best_crashes is None or crashes < best_crashes:
                best_code, best_crashes = code, crashes
            if crashes == 0:
                return best_code            # verified and robust: done
            error = "raises on simple edge-case inputs"
            messages = messages + [
                {"role": "assistant", "content": reply},
                {
                    "role": "user",
                    "content": _fill(
                        RETRY, problem, tests,
                        "It passes the given examples, but it raises on simple "
                        "edge-case inputs (empty inputs, zeros, negatives, "
                        "duplicates):\n" + probe_edges(code, tests, entry) +
                        "\nMake it robust without changing the results the "
                        "examples require.",
                    ),
                },
            ]
            continue

        error = detail
        if best_crashes is None and code:
            best_code = code              # last-resort fallback, unverified
        templates = [RETRY, SIMPLIFY, RETRY]
        template = templates[min(calls - 1, len(templates) - 1)]
        messages = messages + [
            {"role": "assistant", "content": reply or "(empty reply)"},
            {"role": "user", "content": _fill(template, problem, tests, detail[:MAX_FEEDBACK])},
        ]

    if best_code:
        return best_code
    return "# no solution produced\n" + (("# " + error[:200] + "\n") if error else "")
