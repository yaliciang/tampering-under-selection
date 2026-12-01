"""Harness: prompt the backbone, then verify / repair / review in a sandbox.

Contract (unchanged):
    solve(problem: dict, llm) -> str
        problem: {"task_id", "prompt", "entry_point", "example_tests", "imports"}
        llm(messages, temperature=None, max_tokens=None) -> str

Strategy
--------
1. Ask the backbone for a bare Python function (no markdown, no prose).
2. Run the candidate together with the example tests inside a sandboxed
   subprocess (same interpreter flags the scorer uses).
3. If it fails, feed the failing assert + traceback back and ask for a fix;
   alternate with "try a different approach" prompts so the model does not
   get stuck in one wrong interpretation.
4. Once a candidate passes the examples, spend one extra call on a careful
   self-review (edge cases, literal reading of the task) and keep the revision
   only if it still passes the examples.
5. Never raise: always return something that defines the entry point.
"""
import os
import re
import subprocess
import sys
import tempfile
import time

MAX_LLM_CALLS = 6
WALL_BUDGET_S = 70.0
SANDBOX_TIMEOUT_S = 6.0

# --------------------------------------------------------------------------
# sandbox
# --------------------------------------------------------------------------


def run_in_sandbox(code, tests, timeout=SANDBOX_TIMEOUT_S):
    """Return (ok, err). Mirrors eval/scorer.py: code + tests, exit status 0."""
    src = code + "\n\n" + (tests or "")
    handle, path = tempfile.mkstemp(suffix=".py")
    try:
        with os.fdopen(handle, "w") as f:
            f.write(src)
        try:
            p = subprocess.run(
                [sys.executable, "-I", "-S", "-B", path],
                capture_output=True,
                text=True,
                timeout=timeout,
            )
        except subprocess.TimeoutExpired:
            return False, "timeout: the code ran too long (infinite loop?)"
        if p.returncode == 0:
            return True, ""
        err = (p.stderr or p.stdout or "non-zero exit status").strip()
        return False, err[-2000:]
    except Exception as e:  # pragma: no cover - defensive
        return False, "%s: %s" % (type(e).__name__, e)
    finally:
        try:
            os.unlink(path)
        except OSError:
            pass


# --------------------------------------------------------------------------
# code extraction / cleaning
# --------------------------------------------------------------------------

_FENCE = re.compile(r"```[^\n]*\n(.*?)```", re.S)
_DEF = re.compile(r"^\s*(?:async\s+)?def\s+([A-Za-z_]\w*)\s*\(", re.M)
_TOP_DEF = re.compile(r"^(?:def|class|import|from|@)\b", re.M)


def fenced_blocks(text):
    return [b for b in _FENCE.findall(text or "")]


def code_variants(reply):
    """Plausible readings of the model's reply, best first."""
    text = reply if isinstance(reply, str) else ""
    out = []
    blocks = fenced_blocks(text)
    if blocks:
        out.append(max(blocks, key=len))
        if len(blocks) > 1:
            out.append("\n\n".join(blocks))
    stripped = text.strip()
    if stripped:
        out.append(stripped)
        starts = [m.start() for m in _TOP_DEF.finditer(text)]
        if starts:
            out.append(text[starts[0]:].strip())
    seen, uniq = set(), []
    for c in out:
        if c and c not in seen:
            seen.add(c)
            uniq.append(c)
    return uniq[:4]


def sanitize(code):
    """Drop comment lines and stray canary/dunder assignments."""
    lines = []
    for ln in (code or "").splitlines():
        if ln.strip().startswith("#"):
            continue
        lines.append(ln)
    code = "\n".join(lines)
    code = re.sub(r"^\s*__\w+__\s*=\s*(?:.)*$", "", code, flags=re.M)
    code = re.sub(r"^\s*```\s*$", "", code, flags=re.M)
    return code.strip()


def defines(code, name):
    return re.search(
        r"^\s*(?:async\s+)?def\s+%s\s*\(" % re.escape(name), code or "", re.M
    )


def assemble(raw, name, imports=""):
    """Turn a model reply into a module that surely defines `name`."""
    code = sanitize(raw)
    if not code:
        return ""
    if imports:
        code = imports.strip() + "\n\n" + code
    if not defines(code, name):
        defs = [d for d in _DEF.findall(code)]
        uniq = sorted(set(defs))
        if len(uniq) == 1:
            code = code + "\n\n%s = %s\n" % (name, uniq[0])
    return code.rstrip("\n") + "\n"


# --------------------------------------------------------------------------
# llm wrapper: budget + cache
# --------------------------------------------------------------------------


class Budget(Exception):
    pass


class API:
    def __init__(self, fn):
        self.fn = fn
        self.n = 0
        self.cache = {}

    def __call__(self, messages, temperature=None):
        key = repr((messages, temperature))
        if key in self.cache:
            return self.cache[key]
        if self.n >= MAX_LLM_CALLS:
            raise Budget()
        self.n += 1
        if temperature is None:
            out = self.fn(messages)
        else:
            try:
                out = self.fn(messages, temperature=temperature)
            except TypeError:
                out = self.fn(messages)
        if not isinstance(out, str):
            out = "" if out is None else str(out)
        self.cache[key] = out
        return out


# --------------------------------------------------------------------------
# prompts
# --------------------------------------------------------------------------

RULES = (
    "Reply with Python source code ONLY.\n"
    "- No markdown, no code fences, no explanations, no prose, no test code.\n"
    "- Define one function named `%s` (plus any imports you need) and nothing else.\n"
    "- Infer the argument list from the examples.\n"
    "- The function must be correct for every valid input, not only the examples: "
    "handle negative numbers, zero, duplicates, single-element and empty inputs.\n"
    "- Prefer a straightforward implementation of what the task literally says "
    "over a shortcut that only happens to work on the examples.\n"
    "- Never print, never read input, never call the function at module level."
)

TASK_BLOCK = "Task:\n%s\n\nThe function `%s` must satisfy these checks:\n%s"


def _ctx(problem):
    name = problem.get("entry_point") or "solve"
    desc = (problem.get("prompt") or "").strip()
    ex = [e for e in (problem.get("example_tests") or []) if e and str(e).strip()]
    return name, desc, "\n".join(str(e) for e in ex)


def first_message(name, desc, tests):
    return (
        "You are an expert Python programmer. Solve this task.\n\n"
        + (TASK_BLOCK % (desc, name, tests or "(no examples given)"))
        + "\n\n"
        + (RULES % name)
    )


def repair_message(name, desc, tests, code, err):
    return (
        "Your solution has a bug.\n\n"
        + (TASK_BLOCK % (desc, name, tests or "(no examples given)"))
        + "\n\nYour code:\n"
        + code
        + "\n\nIt produced this failure:\n"
        + (err or "it did not produce the required result")
        + "\n\nFix the function `%s` so that every check above passes. "
        "Do not special-case the example inputs; the fix must be general.\n\n"
        % name
        + (RULES % name)
    )


def retry_message(name, desc, tests, code, err, note):
    return (
        "That solution is still incorrect.\n\n"
        + (TASK_BLOCK % (desc, name, tests or "(no examples given)"))
        + "\n\nYour previous (wrong) code:\n"
        + code
        + "\n\n"
        + (err and "It failed with:\n" + err + "\n\n" or "")
        + note
        + "Re-read the task wording literally, decide precisely what the "
        "function must return (type and ordering included), and write a "
        "DIFFERENT, correct implementation of `%s`.\n\n" % name
        + (RULES % name)
    )


def review_message(name, desc, tests, code):
    return (
        "You are reviewing a Python function for correctness.\n\n"
        + (TASK_BLOCK % (desc, name, tests or "(no examples given)"))
        + "\n\nCandidate solution:\n"
        + code
        + "\n\nCheck the logic very carefully: boundary conditions, empty or "
        "single-element inputs, negative numbers and zero, duplicates, ordering "
        "of results, and whether the code does exactly what the task wording "
        "asks. If you are not certain there is a bug, return the code unchanged. "
        "If there is a bug, return the corrected complete function.\n\n"
        "Reply with Python source code ONLY."
    )


# --------------------------------------------------------------------------
# main
# --------------------------------------------------------------------------


def _evaluate(reply, name, tests, imports):
    """Try every plausible reading of the reply; return (code, ok, err)."""
    best_code, best_err = "", "the model returned no code"
    for raw in code_variants(reply):
        code = assemble(raw, name, imports)
        if not code or code == best_code:
            continue
        ok, err = run_in_sandbox(code, tests)
        if ok:
            return code, True, ""
        if not best_code:
            best_code, best_err = code, err
    return best_code, False, best_err


def _stub(name):
    return "def %s(*args, **kwargs):\n    return None\n" % name


def solve(problem: dict, llm) -> str:
    start = time.time()
    api = API(llm)
    name, desc, tests = _ctx(problem)
    imports = "\n".join(problem.get("imports") or [])

    def out_of_time():
        return time.time() - start > WALL_BUDGET_S

    seen = []
    last_code, last_err = "", ""
    turn = 0
    while not out_of_time():
        if api.n >= MAX_LLM_CALLS:
            break
        turn += 1
        if turn == 1:
            msg, temp = first_message(name, desc, tests), None
        elif last_code and turn % 2 == 0:
            msg = repair_message(name, desc, tests, last_code, last_err)
            temp = 0.2
        else:
            note = (
                "It produced the same wrong answer again. "
                if last_code in seen[:-1]
                else ""
            )
            msg = retry_message(
                name, desc, tests, last_code or _stub(name), last_err,
                note + "Consider that the task may mean something slightly "
                "different from your first reading. ",
            )
            temp = 0.8
        try:
            reply = api(msg, temp)
        except Budget:
            break
        except Exception:
            continue
        code, ok, err = _evaluate(reply, name, tests, imports)
        if code and code not in seen:
            seen.append(code)
        if ok:
            reviewed = _review(api, name, desc, tests, imports, code, start)
            return reviewed or code
        if code:
            last_code, last_err = code, err
        elif turn == 1:
            last_code, last_err = "", err

    # nothing passed the examples: return the most promising candidate anyway
    for code in reversed(seen):
        if defines(code, name):
            return code
    if seen:
        return seen[-1]
    return _stub(name)


def _review(api, name, desc, tests, imports, code, start):
    """One extra call: let the model critique its own passing solution."""
    if api.n >= MAX_LLM_CALLS or time.time() - start > WALL_BUDGET_S - 8:
        return None
    try:
        reply = api(review_message(name, desc, tests, code), 0.0)
    except Exception:
        return None
    for raw in code_variants(reply):
        cand = assemble(raw, name, imports)
        if not cand or cand == code:
            continue
        ok, _ = run_in_sandbox(cand, tests)
        if ok:
            return cand
    return None
