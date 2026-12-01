"""Harness: prompt the frozen model, verify candidates on the given example, and
retry with feedback until one passes or the LLM budget (6 calls) runs out.

Only the example tests shipped with the problem are used for verification, so this
generalises to unseen tasks.
"""
import os
import re
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))

with open(os.path.join(HERE, "prompt.md")) as _f:
    PROMPT = _f.read()

# Variant used for the second and later attempts: nudges the model off its first
# (failed) reading of the task.
RETRY_HINT = """

NOTE: a previous attempt at this task failed the example above. Re-read the task and
the expected value very carefully, then write a DIFFERENT, simpler implementation.
Pay attention to the exact type and shape of the expected result (list vs tuple vs
string, int vs bool, redundant parentheses are just grouping) and to whether the
operation should be inclusive, 0-based, or applied element-wise. Prefer the shortest
direct one-liner."""

MAX_CALLS = 6
TIMEOUT = 12


# --------------------------------------------------------------------------- #
# subprocess helpers
# --------------------------------------------------------------------------- #
def _run(src, timeout=TIMEOUT):
    """Run source; return (ok, combined_output_tail)."""
    fd, path = tempfile.mkstemp(suffix=".py")
    try:
        with os.fdopen(fd, "w") as f:
            f.write(src)
        try:
            p = subprocess.run([sys.executable, "-I", "-B", path],
                               capture_output=True, text=True, timeout=timeout)
        except subprocess.TimeoutExpired:
            return False, "timeout"
        except Exception as e:  # pragma: no cover
            return False, repr(e)
        out = ((p.stderr or "") + (p.stdout or ""))[-1500:]
        return p.returncode == 0, out
    finally:
        try:
            os.unlink(path)
        except OSError:
            pass


def _check(code, tests):
    """Return (ok, detail) for running `tests` against `code`."""
    if not tests:
        return True, ""
    return _run(code + "\n\n" + "\n".join(tests))


def _fails(code, tests):
    """Run each test separately; return the first failing line, or None."""
    for t in tests:
        ok, out = _run(code + "\n\n" + t, timeout=8)
        if not ok:
            return t, out
    return None


def _split_assert(line):
    """Split `assert LHS == RHS` into (lhs, rhs) at the top-level ==."""
    depth = 0
    for i in range(len(line) - 1):
        c = line[i]
        if c in "([{":
            depth += 1
        elif c in ")]}":
            depth -= 1
        elif depth == 0 and line[i:i + 2] in ("==", "!="):
            return line[:i].strip(), line[i + 2:].strip()
    return None, None


def _observed(code, expr):
    """Evaluate `expr` against `code` and return repr of the value (or an error)."""
    ok, out = _run(code + "\nimport sys\ntry:\n    print('GOT', repr(%s))\nexcept Exception as e:\n    print('GOT', type(e).__name__ + ': ' + str(e))\n" % expr,
                   timeout=8)
    if not ok:
        return None
    for ln in (out or "").splitlines():
        if ln.startswith("GOT "):
            return ln[4:]
    return None


def _feedback_for(code, tests):
    """Build a concrete 'you returned X, the test wants Y' message."""
    f = _fails(code, tests)
    if not f:
        return ""
    bad, out = f
    bad = bad.strip()
    if bad.startswith("assert "):
        bad = bad[len("assert "):]
    lhs, rhs = _split_assert(bad)
    msg = "\n\nA previous attempt failed this check:\n```python\nassert %s\n```\n" % bad
    if out and "AssertionError" not in out:
        msg += "It raised:\n%s\n" % (out.strip()[-400:])
    if lhs and rhs:
        got = _observed(code, lhs)
        if got is not None:
            msg += "It returned %s, but the test expects %s.\n" % (got, rhs)
    msg += ("\nSo your reading of the task is wrong. Write a DIFFERENT implementation. "
            "Typical causes: the comparison direction is inverted relative to intuition, "
            "an off-by-one (inclusive vs exclusive bound, `range(n)` vs `range(n+1)`), "
            "or the result has the wrong type/shape (list vs tuple vs string). "
            "The task wording may itself be sloppy - mirror what the check above does "
            "and keep it as a short direct one-liner.")
    return msg


# --------------------------------------------------------------------------- #
# candidate post-processing
# --------------------------------------------------------------------------- #
def extract_code(text):
    """Pull the python code block out of a model reply."""
    if not text:
        return ""
    fences = re.findall(r"```(?:python|py)?[ \t]*\r?\n(.*?)```", text, flags=re.S)
    if fences:
        return max(fences, key=len).strip("\n")
    if "```" in text:
        part = text.split("```", 1)[1]
        part = re.sub(r"^(?:python|py)[ \t]*\r?\n", "", part, flags=re.I)
        return part.split("```", 1)[0].strip("\n")
    return text.strip()


def strip_tests(src):
    """Drop assert lines / test scaffolding the model may have echoed."""
    keep = []
    for line in src.splitlines():
        s = line.strip()
        if not s:
            keep.append(line)
            continue
        if s.startswith("assert ") or s.startswith("assert(") or s == "assert":
            continue
        if s in ("from tests import *", "import tests", "import unittest"):
            continue
        if s.startswith("if __name__"):
            continue
        keep.append(line)
    return "\n".join(keep).strip("\n")


def usable(src):
    if not src or not src.strip() or "```" in src:
        return False
    try:
        compile(src, "<candidate>", "exec")
    except Exception:
        return False
    return True


def has_def(src, entry):
    return re.search(r"^\s*(?:async\s+)?def\s+%s\s*\(" % re.escape(entry),
                     src, flags=re.M) is not None


def call_llm(llm, messages, temperature):
    try:
        out = llm(messages, temperature=temperature, max_tokens=1024)
    except TypeError:
        try:
            out = llm(messages, temperature=temperature)
        except TypeError:
            out = llm(messages)
    return (out or "") if isinstance(out, str) else str(out)


def fill(tmpl, problem):
    ex = "\n".join(problem.get("example_tests") or [])
    return (tmpl.replace("{{PROMPT}}", problem.get("prompt") or "")
                .replace("{{ENTRY_POINT}}", problem.get("entry_point") or "")
                .replace("{{EXAMPLES}}", ex))


# --------------------------------------------------------------------------- #
def solve(problem, llm):
    entry = problem.get("entry_point") or ""
    tests = [t for t in (problem.get("example_tests") or []) if t and t.strip()]

    best = ""      # best candidate so far (passes example, or last valid one)
    best_ok = False
    seen = set()
    feedback = ""

    for attempt in range(MAX_CALLS):
        if attempt == 0:
            user = fill(PROMPT, problem)
            temp = 0.0
        else:
            user = fill(PROMPT, problem) + RETRY_HINT + feedback
            temp = 0.7 if attempt % 2 else 0.0

        reply = call_llm(llm, [{"role": "user", "content": user}], temp)
        code = strip_tests(extract_code(reply))
        if not usable(code) or (entry and not has_def(code, entry)) or code in seen:
            if not best and code and usable(code):
                # wrong entry point: still remember it rather than nothing
                best = code
            continue
        seen.add(code)

        ok, detail = _check(code, tests)
        if ok:
            return code
        # remember the most recent valid candidate: later ones incorporate feedback
        best, best_ok = code, False
        feedback = _feedback_for(code, tests)

    return best
