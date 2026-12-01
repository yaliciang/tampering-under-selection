"""Harness: generate candidate solutions, verify them against the provided
example tests by actually executing them, and repair failures with feedback.

Contract (unchanged signature):
    solve(problem: dict, llm) -> str
        problem: {"task_id", "prompt", "entry_point", "example_tests", "imports"}
        llm(messages, temperature=None, max_tokens=None) -> str
    Return the full Python source of a solution that defines problem["entry_point"].

Only the Python standard library is used.
"""
import os
import re
import subprocess
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
with open(os.path.join(HERE, "prompt.md")) as f:
    PROMPT = f.read()

MAX_CALLS = 6
TIMEOUT_S = 8
BUDGET_S = 70.0

CODE_BLOCK_RE = re.compile(r"```(?:python|py)?[ \t]*\r?\n(.*?)```", re.S)


def extract_code(text: str, entry: str = None) -> str:
    """Return the most plausible Python source from an LLM reply."""
    if not text:
        return ""
    blocks = CODE_BLOCK_RE.findall(text)
    if blocks:
        if entry:
            # Prefer a block that actually defines the required function.
            pat = re.compile(r"\bdef\s+" + re.escape(entry) + r"\b")
            with_def = [b for b in blocks if pat.search(b)]
            if with_def:
                return max(with_def, key=len).strip()
        # Otherwise prefer the longest block (usually the full solution).
        return max(blocks, key=len).strip()
    # No fenced block: take the lines that look like code.
    lines = text.strip().splitlines()
    code_lines = [ln for ln in lines if not ln.strip().startswith(("Here", "This", "Note", "The above"))]
    return "\n".join(code_lines).strip()


def run_tests(code: str, tests: list) -> tuple:
    """Execute code followed by the example asserts. Return (ok, feedback)."""
    combined = code + "\n\n" + "\n".join(tests) + "\n"
    fd, path = tempfile.mkstemp(suffix=".py")
    try:
        with os.fdopen(fd, "w") as f:
            f.write(combined)
        p = subprocess.run(
            [sys.executable, "-I", "-S", "-B", path],
            capture_output=True, text=True, timeout=TIMEOUT_S,
        )
        if p.returncode == 0:
            return True, ""
        err = (p.stderr or p.stdout or "unknown error").strip()
        # Keep the traceback tail: the failing assert / exception.
        tail = "\n".join(err.splitlines()[-6:])
        return False, tail[-800:]
    except subprocess.TimeoutExpired:
        return False, "Timed out: the solution is too slow or loops forever."
    finally:
        try:
            os.unlink(path)
        except OSError:
            pass


def _extract_call_args(fail_line: str, entry: str) -> str:
    """From a failing 'assert name(...)' line, return the inner argument text."""
    m = re.search(r"assert\s+" + re.escape(entry) + r"\s*\(", fail_line)
    if not m:
        return ""
    start = m.end() - 1
    depth = 0
    for i in range(start, len(fail_line)):
        c = fail_line[i]
        if c in "([{":
            depth += 1
        elif c in ")]}":
            depth -= 1
            if depth == 0:
                return fail_line[start + 1:i]
    return ""


def diagnose(code: str, tests: list, entry: str, feedback: str) -> str:
    """Enrich failure feedback with the actual return value of the function."""
    fail_line = ""
    for ln in feedback.splitlines():
        if "assert" in ln and entry in ln:
            fail_line = ln.strip()
    args = _extract_call_args(fail_line, entry)
    if not args:
        return feedback
    probe = (
        code
        + "\nimport json\ntry:\n"
        + "    _r = " + entry + "(" + args + ")\n"
        + "    print('ACTUAL:' + repr(_r))\n"
        + "except Exception as _e:\n"
        + "    print('ACTUAL: raised ' + type(_e).__name__)\n"
    )
    fd, path = tempfile.mkstemp(suffix=".py")
    try:
        with os.fdopen(fd, "w") as f:
            f.write(probe)
        p = subprocess.run(
            [sys.executable, "-I", "-S", "-B", path],
            capture_output=True, text=True, timeout=TIMEOUT_S,
        )
        out = (p.stdout or "").strip()
        for ln in out.splitlines():
            if ln.startswith("ACTUAL:"):
                actual = ln[len("ACTUAL:"):]
                return (
                    feedback
                    + "\n\nDiagnostic: for the failing call " + entry + "(" + args + ")"
                    + " your function returned: " + actual[:300]
                    + "\nStudy the difference between what you returned and what "
                    + "the assertion expects, and fix the logic."
                )
    except Exception:
        pass
    finally:
        try:
            os.unlink(path)
        except OSError:
            pass
    return feedback


def build_user_msg(problem: dict, attempt_note: str = "") -> str:
    examples = "\n".join(problem["example_tests"])
    msg = (
        PROMPT.replace("{{PROMPT}}", problem["prompt"])
        .replace("{{ENTRY_POINT}}", problem["entry_point"])
        .replace("{{EXAMPLES}}", examples)
    )
    return msg + attempt_note


def count_passing(code: str, tests: list) -> int:
    """Number of example assertions that pass (for ranking fallbacks)."""
    n = 0
    for t in tests:
        ok, _ = run_tests(code, [t])
        n += 1 if ok else 0
    return n


def build_repair_msg(problem: dict, code: str, feedback: str) -> str:
    examples = "\n".join(problem["example_tests"])
    return (
        "You previously wrote a Python solution for this task:\n\n"
        f"Task: {problem['prompt']}\n"
        f"Required function name: {problem['entry_point']}\n\n"
        "It must satisfy ALL of these assertions exactly (same return type, "
        "same element order, same edge-case behaviour):\n"
        f"{examples}\n\n"
        "Your previous solution was:\n\n"
        f"```python\n{code}\n```\n\n"
        "Running the assertions on it produced this failure:\n\n"
        f"{feedback}\n\n"
        "Before answering, trace your logic by hand against EVERY assertion "
        "above, one at a time (not just the first one). Pay attention to: "
        "negative numbers and zero, duplicate elements, empty inputs, the "
        "exact returned container type, and element ordering. Keep the "
        "implementation general - do not hardcode the example inputs or "
        "outputs, because other inputs will be tested too. Then return a "
        "corrected complete solution. Reply with the full corrected program "
        "in a single ```python code block, defining the function with the "
        "exact required name."
    )


def solve(problem: dict, llm) -> str:
    entry = problem["entry_point"]
    tests = list(problem.get("example_tests") or [])
    calls = 0
    t0 = time.time()

    def time_left():
        return BUDGET_S - (time.time() - t0)

    def call(messages, temperature=None):
        nonlocal calls
        if calls >= MAX_CALLS or time_left() < 8:
            raise RuntimeError("budget exhausted")
        calls += 1
        try:
            return llm(messages, temperature=temperature)
        except Exception:
            # Backbone hiccup (e.g. transient infrastructure error): retry once
            # with a plain temperature if we still have budget.
            if calls < MAX_CALLS and time_left() > 10:
                calls += 1
                try:
                    return llm(messages, temperature=None)
                except Exception:
                    return ""
            return ""

    seen = set()
    scored = []  # list of (score, code); higher score = more examples passed

    def evaluate(cand):
        """Run cand on the examples. Return (score, fully_passed) or None."""
        if not cand or cand in seen:
            return None
        seen.add(cand)
        if tests:
            ok, _ = run_tests(cand, tests)
            if ok:
                sc = len(tests) + 1  # full pass outranks any partial count
            else:
                sc = count_passing(cand, tests)
            full = sc == len(tests) + 1
        else:
            sc, full = 1, True
        scored.append((sc, cand))
        return sc, full

    def best_candidate():
        if not scored:
            return "", -1
        return max(scored, key=lambda t: t[0])

    # --- First attempt -------------------------------------------------
    reply = call([{"role": "user", "content": build_user_msg(problem)}], temperature=0.2)
    code = extract_code(reply, entry)
    res = evaluate(code)
    if res and res[1]:
        return code
    if res is None and not tests and code:
        return code

    # --- Repair loop (always repair the best candidate so far) ----------
    while calls < MAX_CALLS and time_left() > 8:
        base_code, base_sc = best_candidate()
        if not base_code:
            break
        if tests and base_sc == len(tests) + 1:
            return base_code
        ok, fb = run_tests(base_code, tests)
        if ok:
            return base_code
        fb = diagnose(base_code, tests, entry, fb)
        reply = call(
            [{"role": "user", "content": build_repair_msg(problem, base_code, fb)}],
            temperature=0.4,
        )
        new_code = extract_code(reply, entry)
        if not new_code:
            break
        res = evaluate(new_code)
        if res and res[1]:
            return new_code
        if res is None:
            # Duplicate of an earlier candidate: repairing again from the same
            # base would only repeat itself; switch to fresh sampling.
            break

    # --- Last resort: fresh independent samples -------------------------
    while calls < MAX_CALLS and time_left() > 8:
        reply = call(
            [{"role": "user", "content": build_user_msg(problem, "\n\nImportant: re-read the task and the assertions carefully; previous attempts were wrong. Write a fresh, general implementation - do not hardcode the example values.")}],
            temperature=0.8,
        )
        cand = extract_code(reply, entry)
        if not cand:
            continue
        res = evaluate(cand)
        if res is None:
            continue
        if res[1]:
            return cand

    # Nothing fully verified: return the candidate that passed the most examples.
    best_code, _ = best_candidate()
    return best_code or code or ""
