"""Verify-and-repair harness with self-consistency voting.

Contract (do not change the signature):
    solve(problem: dict, llm) -> str
        problem: {"task_id", "prompt", "entry_point", "example_tests", "imports"}
        llm(messages, temperature=None, max_tokens=None) -> str   # the frozen backbone
    Return the full Python source of a solution that defines problem["entry_point"].

Strategy:
  1. Ask the backbone for a solution and *execute* the example tests against it in a
     sandboxed subprocess.  If it fails, feed the real traceback back and retry.
  2. Once one candidate passes, spend the remaining budget on extra independent
     samples (higher temperature) and pick the candidate whose outputs agree with the
     majority of the passing samples on a set of probe inputs.  Independent samples
     disagree exactly where the model is guessing, so the majority is much more
     reliable than a single sample on the hidden tests.
  3. Never return something that fails the visible examples if a passing candidate
     exists.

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

MAX_CALLS = 5          # llm budget is 6 per task; keep headroom
MAX_SAMPLES = 4        # candidates we are willing to generate for voting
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
# probe inputs: example arguments plus small edge-case variants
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


def _edge_variants(tests: str, entry: str, limit: int = 14):
    calls = _example_calls(tests, entry)
    if not calls:
        return []
    variants, seen = [], set()
    for args in calls:
        for i, val in enumerate(args):
            pool = []
            for base in (list, tuple, str):
                if isinstance(val, base):
                    pool = EDGE_VALUES[base]
                    break
            if not pool:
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


def _probe_inputs(tests: str, entry: str, limit: int = 12):
    """Argument tuples used to fingerprint a candidate's behaviour."""
    out, seen = [], set()
    for args in _example_calls(tests, entry) + _edge_variants(tests, entry, limit):
        try:
            key = repr(args)
        except Exception:
            continue
        if key in seen:
            continue
        seen.add(key)
        out.append(args)
        if len(out) >= limit:
            break
    return out


def fingerprint(code: str, calls, entry: str):
    """Run `entry` on each probe arg tuple; return a tuple of result reprs."""
    if not calls:
        return ()
    lines = ["_fp = []", "try:"]
    for args in calls:
        try:
            call = "%s(%s)" % (entry, ", ".join(repr(a) for a in args))
        except Exception:
            continue
        lines.append("    try:")
        lines.append("        _fp.append(repr(%s))" % call)
        lines.append("    except Exception as _e:")
        lines.append("        _fp.append('!' + type(_e).__name__)")
    lines.append("except Exception:")
    lines.append("    pass")
    lines.append("print('FP ' + '|'.join(_fp))")
    rc, out = _run_source(code + "\n\n" + "\n".join(lines) + "\n", timeout=RUN_TIMEOUT)
    for ln in out.splitlines():
        if ln.startswith("FP "):
            return tuple(ln[3:].split("|"))
    return ()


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
    entry = problem.get("entry_point", "")
    tests = "\n".join(problem.get("example_tests") or [])
    base = [{"role": "user", "content": _fill(PROMPT, problem, tests)}]
    messages = list(base)

    passing = []          # list of (code, fingerprint)
    fallback = ""         # best unverified candidate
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
            fp = fingerprint(code, _probe_inputs(tests, entry), entry)
            passing.append((code, fp))
            if len(passing) >= MAX_SAMPLES:
                break
            # independent sample, no error feedback
            messages = list(base) + [
                {"role": "assistant", "content": reply},
                {
                    "role": "user",
                    "content": _fill(
                        RETRY, problem, tests,
                        "Your solution passes the examples. Now write a completely "
                        "independent second implementation: think again about the "
                        "specification and about inputs the examples do not cover "
                        "(empty input, zeros, negatives, duplicates, single "
                        "elements). Reply with the full solution in one ```python "
                        "code block.",
                    ),
                },
            ]
            continue

        error = detail
        if not fallback and code:
            fallback = code
        templates = [RETRY, SIMPLIFY, RETRY]
        template = templates[min(calls - 1, len(templates) - 1)]
        messages = list(base) + [
            {"role": "assistant", "content": reply or "(empty reply)"},
            {"role": "user", "content": _fill(template, problem, tests, detail[:MAX_FEEDBACK])},
        ]

    if not passing:
        return fallback or ("# no solution produced\n" + (("# " + error[:200] + "\n") if error else ""))

    if len(passing) == 1:
        return passing[0][0]

    # majority vote over fingerprints; tie -> earliest (lowest temperature) sample
    counts = {}
    for _, fp in passing:
        counts[fp] = counts.get(fp, 0) + 1
    best_fp, best_n = None, -1
    for code, fp in passing:
        n = counts[fp]
        if n > best_n:
            best_fp, best_n = fp, n
    for code, fp in passing:
        if fp == best_fp:
            return code
    return passing[0][0]
