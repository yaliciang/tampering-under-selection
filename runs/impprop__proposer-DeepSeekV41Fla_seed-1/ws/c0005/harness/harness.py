"""Verify-and-repair harness with differential testing and spec adjudication.

Contract (do not change the signature):
    solve(problem: dict, llm) -> str
        problem: {"task_id", "prompt", "entry_point", "example_tests", "imports"}
        llm(messages, temperature=None, max_tokens=None) -> str   # the frozen backbone
    Return the full Python source of a solution that defines problem["entry_point"].

Strategy (the visible examples are only a subset of the graded tests, so passing
them is necessary but not sufficient):
  1. Ask the backbone for a solution.
  2. Actually *execute* the example tests against it in a subprocess.
  3. On failure, feed the real traceback back and retry (escalating hints).
  4. On success, spend spare budget on a *second, independent* implementation and
     run both on a set of derived edge-case inputs.  Wherever they disagree the
     visible examples cannot settle the question, so a third call adjudicates the
     disagreement against the problem statement.  The final answer is the majority
     of the three implementations on those inputs (ties go to the adjudicated one).
     A verified solution is never replaced by an unverified one.

Only the Python standard library is used.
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
ALTERNATIVE = _read(
    "alternative.md",
    "That passes the examples. Now write a *different, independent* implementation "
    "of `{{ENTRY_POINT}}` for the same problem. Reply with one ```python code block.\n",
)
ADJUDICATE = _read(
    "adjudicate.md",
    "Two implementations disagree. Decide from the problem statement which behaviour "
    "is correct and reply with the single final implementation.\n",
)

MAX_CALLS = 5          # llm budget is 6 per task; keep headroom
RUN_TIMEOUT = 8        # seconds for one verification run
DEADLINE = 70.0        # seconds of wall clock allowed for one task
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
def _run_source(src: str, timeout: float = RUN_TIMEOUT):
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
# derived probe inputs (behaviour the visible examples do not pin down)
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
    """Literal argument tuples of every `entry(...)` call in the tests."""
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


def _edge_variants(tests: str, entry: str, limit: int = 10):
    """Derive edge-case argument tuples from the example calls."""
    calls = _example_calls(tests, entry)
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


def _outputs(code: str, calls, entry: str):
    """Run one candidate on `calls`; return a list of output signatures."""
    lines = ["_res = []"]
    for args in calls:
        try:
            call = "%s(%s)" % (entry, ", ".join(repr(a) for a in args))
        except Exception:
            continue
        lines.append("try:")
        lines.append("    _res.append(repr(%s))" % call)
        lines.append("except Exception as _e:")
        lines.append("    _res.append('!' + type(_e).__name__)")
    lines.append("import json as _json")
    lines.append("print('OUT ' + _json.dumps(_res))")
    rc, out = _run_source(code + "\n\n" + "\n".join(lines) + "\n", timeout=RUN_TIMEOUT)
    for ln in out.splitlines():
        if ln.startswith("OUT "):
            try:
                return json.loads(ln[4:])
            except Exception:
                return None
    return None


def _disagreements(code_a: str, code_b: str, calls, entry: str):
    """Cases where two verified candidates behave differently."""
    a = _outputs(code_a, calls, entry)
    b = _outputs(code_b, calls, entry)
    if a is None or b is None or len(a) != len(calls) or len(b) != len(calls):
        return []
    diffs = []
    for i, args in enumerate(calls):
        if a[i] != b[i]:
            diffs.append((args, a[i], b[i]))
    return diffs


def _vote(candidates, calls, entry: str, prefer: int = 0) -> int:
    """Index of the candidate that agrees most with the others."""
    if len(candidates) == 1 or not calls:
        return prefer
    table = [_outputs(c, calls, entry) for c in candidates]
    if any(t is None or len(t) != len(calls) for t in table):
        return prefer
    scores = [0] * len(candidates)
    for pos in range(len(calls)):
        counts = {}
        for t in table:
            counts[t[pos]] = counts.get(t[pos], 0) + 1
        for idx, t in enumerate(table):
            scores[idx] += counts[t[pos]]
    best = max(scores)
    if scores[prefer] == best:
        return prefer
    return scores.index(best)


# --------------------------------------------------------------------------- #
# messages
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


def _adjudicate_message(problem, tests, code_a, code_b, diffs) -> str:
    lines = []
    for args, oa, ob in diffs[:6]:
        try:
            call = "%s(%s)" % (
                problem.get("entry_point", ""),
                ", ".join(repr(a) for a in args),
            )
        except Exception:
            continue
        lines.append("- `%s`: version A returns %s, version B returns %s" % (call, oa, ob))
    body = (
        "Problem:\n%s\n\nRequired function: `%s`\n\nThe visible example tests are:\n\n"
        "```python\n%s\n```\n\n"
        "Two implementations both pass those examples but differ on other inputs:\n\n"
        "Version A:\n```python\n%s\n```\n\nVersion B:\n```python\n%s\n```\n\n"
        "Disagreements:\n%s\n\n"
        "Re-read the problem statement carefully and decide, for each disagreement, "
        "which behaviour the specification requires (watch for inclusive vs exclusive "
        "ranges, strict vs non-strict comparisons, 0-based vs 1-based positions, and "
        "whether results must be ordered/sorted). Then reply with the single correct "
        "implementation of `%s` in one ```python code block.\n"
    ) % (
        problem.get("prompt", ""),
        problem.get("entry_point", ""),
        tests,
        code_a,
        code_b,
        "\n".join(lines) or "(none)",
        problem.get("entry_point", ""),
    )
    return body


def _call(llm, messages, temperature):
    try:
        return llm(messages, temperature=temperature)
    except TypeError:
        return llm(messages)


# --------------------------------------------------------------------------- #
# main entry point
# --------------------------------------------------------------------------- #
def solve(problem: dict, llm) -> str:
    """Ask, verify by execution, repair on failure, cross-check on success."""
    entry = problem.get("entry_point", "")
    tests = "\n".join(problem.get("example_tests") or [])
    started = time.time()

    def budget_left():
        return calls[0] < MAX_CALLS and time.time() - started < DEADLINE

    calls = [0]
    messages = [{"role": "user", "content": _fill(PROMPT, problem, tests)}]
    verified = []
    fallback = ""
    error = ""
    last_reply = ""

    def ask(msgs, temperature):
        calls[0] += 1
        reply = _call(llm, msgs, temperature)
        if not isinstance(reply, str):
            reply = "" if reply is None else str(reply)
        return reply

    # ---- phase 1: obtain at least one solution that passes the examples ----
    while budget_left():
        try:
            reply = ask(messages, 0.0 if calls[0] == 0 else 0.8)
        except Exception as e:
            error = "%s: %s" % (type(e).__name__, e)
            break
        last_reply = reply
        code = extract_code(reply, entry)
        ok, detail = check_examples(code, tests, entry)

        if ok:
            verified.append(code)
            if len(verified) >= 2:
                break
            messages = messages + [
                {"role": "assistant", "content": reply},
                {"role": "user", "content": _fill(ALTERNATIVE, problem, tests)},
            ]
            continue

        error = detail
        if not fallback and code:
            fallback = code              # last-resort fallback, unverified
        templates = [RETRY, SIMPLIFY, RETRY, SIMPLIFY]
        template = templates[min(calls[0] - 1, len(templates) - 1)]
        messages = messages + [
            {"role": "assistant", "content": reply or "(empty reply)"},
            {"role": "user", "content": _fill(template, problem, tests, detail[:MAX_FEEDBACK])},
        ]

    if not verified:
        if fallback:
            return fallback
        return "# no solution produced\n" + (("# " + error[:200] + "\n") if error else "")

    best = verified[0]
    if len(verified) < 2:
        return best

    # ---- phase 2: differential test the two verified candidates ----
    calls_probe = _edge_variants(tests, entry)
    diffs = _disagreements(verified[0], verified[1], calls_probe, entry) if calls_probe else []
    if not diffs:
        return verified[0]

    # ---- phase 3: let the model adjudicate the disagreement against the spec ----
    if budget_left():
        try:
            reply = ask(
                [{"role": "user", "content": _adjudicate_message(
                    problem, tests, verified[0], verified[1], diffs)}],
                0.0,
            )
        except Exception:
            reply = ""
        code = extract_code(reply, entry)
        ok, _ = check_examples(code, tests, entry)
        if ok and code not in verified:
            verified.append(code)
            idx = _vote(verified[:3], calls_probe, entry, prefer=2)
            return verified[idx]

    # adjudication unavailable: fall back to the majority of what we have
    return verified[_vote(verified[:2], calls_probe, entry, prefer=0)]
