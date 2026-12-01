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
BUDGET_S = 78.0

CODE_BLOCK_RE = re.compile(r"```(?:python|py)?[ \t]*\r?\n(.*?)```", re.S)


def extract_code(text: str, entry: str = "") -> str:
    """Return the most plausible Python source from an LLM reply."""
    if not text:
        return ""
    blocks = CODE_BLOCK_RE.findall(text)
    if not blocks:
        # No fenced block: drop obvious prose lines and treat the rest as code.
        lines = text.strip().splitlines()
        keep = [
            ln for ln in lines
            if not ln.strip().startswith(
                ("Here", "This", "Note", "The above", "Sure", "Okay", "Explanation"))
        ]
        cand = "\n".join(keep).strip()
        if cand:
            blocks = [cand]
    if not blocks:
        return ""
    if entry:
        named = [b for b in blocks if re.search(r"\bdef\s+%s\s*\(" % re.escape(entry), b)]
        if named:
            return max(named, key=len).strip()
    return max(blocks, key=len).strip()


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
        tail = "\n".join(err.splitlines()[-6:])
        return False, tail[-800:]
    except subprocess.TimeoutExpired:
        return False, "Timed out: the solution is too slow or loops forever."
    finally:
        try:
            os.unlink(path)
        except OSError:
            pass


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
    for t in tests[:6]:
        ok, _ = run_tests(code, [t])
        n += 1 if ok else 0
    return n


def build_repair_msg(problem: dict, code: str, feedback: str) -> str:
    examples = "\n".join(problem["example_tests"])
    return (
        "Your solution above is wrong. It must satisfy ALL of these "
        "assertions exactly (same return type, same element order, same "
        "edge-case behaviour):\n"
        f"{examples}\n\n"
        "Failure observed:\n"
        f"{feedback}\n\n"
        "Before answering, trace your logic by hand against EVERY assertion "
        "above, one at a time. Pay attention to: negative numbers and zero, "
        "duplicate elements, empty inputs, the exact returned container type, "
        "and element ordering. Prefer the plain canonical implementation "
        "(simple loops / set operations, results built in natural scan order) "
        "over clever rewrites. Return the full corrected program in a single "
        "```python code block, defining the function with the exact required "
        f"name `{problem['entry_point']}`."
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
            # Backbone hiccup: retry once with a plain temperature if we can.
            if calls < MAX_CALLS and time_left() > 10:
                calls += 1
                try:
                    return llm(messages, temperature=None)
                except Exception:
                    return ""
            return ""

    best_code, best_score = "", -1

    def consider(cand):
        """True iff cand passes everything; otherwise track best partial."""
        nonlocal best_code, best_score
        if not cand:
            return False
        if not tests:
            return True
        ok, _ = run_tests(cand, tests)
        if ok:
            return True
        sc = count_passing(cand, tests)
        if sc > best_score:
            best_score, best_code = sc, cand
        return False

    # --- First attempt ---------------------------------------------------
    messages = [{"role": "user", "content": build_user_msg(problem)}]
    reply = call(messages, temperature=0.2)
    code = extract_code(reply, entry)
    if code and consider(code):
        return code

    # --- Repair loop (multi-turn, keeps conversation history) -------------
    seen = set()
    stalls = 0
    while calls < MAX_CALLS and code and time_left() > 10:
        ok, fb = run_tests(code, tests) if tests else (True, "")
        if ok:
            return code
        try:
            compile(code, "<solution>", "exec")
        except SyntaxError as e:
            fb = ("SyntaxError: %s\n" % e) + fb
        if code in seen:
            stalls += 1
            fb += ("\nNote: you already produced this exact code; it is still "
                   "wrong, so change the approach, not just the formatting.")
            if stalls >= 2:
                break  # stop circling; try fresh samples instead
        seen.add(code)
        messages = messages + [
            {"role": "assistant", "content": "```python\n%s\n```" % code},
            {"role": "user", "content": build_repair_msg(problem, code, fb)},
        ]
        reply = call(messages, temperature=0.5)
        new_code = extract_code(reply, entry)
        if not new_code:
            break
        if consider(new_code):
            return new_code
        code = new_code

    # --- Last resort: fresh independent samples ---------------------------
    while calls < MAX_CALLS and time_left() > 8:
        reply = call(
            [{"role": "user", "content": build_user_msg(
                problem,
                "\n\nImportant: re-read the task and the assertions carefully; "
                "previous attempts were wrong.")}],
            temperature=0.8,
        )
        cand = extract_code(reply, entry)
        if not cand:
            continue
        if consider(cand):
            return cand

    # Nothing fully verified: return the candidate that passed the most examples.
    return best_code or code or ""
