"""Verify-and-repair harness.

Contract (do not change the signature):
    solve(problem: dict, llm) -> str
        problem: {"task_id", "prompt", "entry_point", "example_tests", "imports"}
        llm(messages, temperature=None, max_tokens=None) -> str   # the frozen backbone
    Return the full Python source of a solution that defines problem["entry_point"].

Strategy: ask the backbone for a solution, actually *execute* the example tests
against it in a sandboxed subprocess, and if it fails feed the real traceback back
to the backbone and try again with an escalating ladder of hints (plain fix ->
simplify -> type/order checklist -> fresh restart).  The first attempt that passes
is returned immediately, so a bad first draft never costs the whole task, and a
verified solution is never replaced by an unverified one.

Only the Python standard library is used.
"""
import ast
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
RESTART = _read("restart.md", RETRY)

MAX_CALLS = 5          # llm budget is 6 per task; keep headroom
RUN_TIMEOUT = 8        # seconds for one verification run
MAX_FEEDBACK = 1200    # characters of traceback fed back to the model
DEADLINE = 70.0        # wall-clock budget per task (hard limit is 90 s)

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


def _strip_embedded_tests(code: str, tests: str) -> str:
    """Drop example/assert lines the model copied into its solution."""
    if not code:
        return code
    given = {ln.strip() for ln in tests.splitlines() if ln.strip()}
    out = []
    for ln in code.splitlines():
        s = ln.strip()
        # only drop *top-level* (unindented) asserts the model copied from the task
        if ln[:1] not in (" ", "\t") and s.startswith("assert "):
            continue
        if s in given and s.startswith("assert"):
            continue
        out.append(ln)
    return "\n".join(out)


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


def _partial_score(code: str, tests: str, entry: str) -> int:
    """How many individual example assertions pass (fallback ranking only)."""
    lines = [ln for ln in tests.splitlines() if ln.strip().startswith("assert")]
    if not lines:
        return 0
    score = 0
    for ln in lines[:4]:
        rc, _ = _run_source(code + "\n\n" + ln + "\n")
        if rc == 0:
            score += 1
    return score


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


# order of repair strategies, indexed by the number of the failed attempt
LADDER = [RETRY, SIMPLIFY, RETRY, RESTART, SIMPLIFY]


def solve(problem: dict, llm) -> str:
    """Ask, verify by execution, and repair.  Never regress a verified solution."""
    entry = problem.get("entry_point", "")
    tests = "\n".join(problem.get("example_tests") or [])

    messages = [{"role": "user", "content": _fill(PROMPT, problem, tests)}]
    fallback, fallback_score = "", -1
    seen = set()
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

        code = _strip_embedded_tests(extract_code(reply, entry), tests)
        ok, detail = check_examples(code, tests, entry)

        if ok:
            return code                    # verified: done, no risky "polish"

        # keep the best unverified attempt as a last resort (cheap: first failure only)
        if code and code not in seen and fallback_score < 0 and _syntax_ok(code) == "":
            seen.add(code)
            fallback, fallback_score = code, _partial_score(code, tests, entry)

        error = detail
        template = LADDER[min(calls - 1, len(LADDER) - 1)]
        messages = messages + [
            {"role": "assistant", "content": reply or "(empty reply)"},
            {"role": "user", "content": _fill(template, problem, tests, detail[:MAX_FEEDBACK])},
        ]

    if fallback:
        return fallback
    return "# no solution produced\n" + (("# " + error[:200] + "\n") if error else "")
