"""Self-correcting harness with self-generated edge-case testing.

Phase 1: generate a candidate solution and repair it against the task's
example tests (executed in a clean subprocess with actual-vs-expected
diagnostics).

Phase 2 (hardening): once the solution passes the examples, ask the backbone
to generate additional edge-case assert tests (boundaries, duplicates,
negatives, ordering, return types), actually run the solution against them,
and repair any genuine mismatches. Self-generated tests that error on the
current solution (bad construction, wrong arity, etc.) are discarded so the
repair loop is never tricked into "fixing" a correct solution to match a
broken test. The repair prompt explicitly instructs the model to verify each
failing test's expected value against the problem statement before changing
the solution, guarding against hallucinated expectations.

Contract (do not change the signature):
    solve(problem: dict, llm) -> str
        problem: {"task_id", "prompt", "entry_point", "example_tests", "imports"}
        llm(messages, temperature=None, max_tokens=None) -> str   # the frozen backbone
    Return the full Python source of a solution that defines problem["entry_point"].

Only the Python standard library is available.
"""
import os
import re
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
with open(os.path.join(HERE, "prompt.md")) as f:
    PROMPT = f.read()

MAX_ATTEMPTS = 3          # phase 1: generate + repair against examples
MAX_SELFTEST_REPAIR = 2   # phase 2: repair against self-generated tests


def extract_code(text: str, entry: str = "") -> str:
    """Extract the solution source from an LLM reply.

    Prefer a ```python code block, picking the one that defines the entry
    point when possible. If there is no code block, fall back to the function
    definition region rather than dumping surrounding prose as code.
    """
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S)
    if blocks:
        if entry:
            for b in blocks:
                if re.search(rf"def\s+{re.escape(entry)}\b", b):
                    return b
        return blocks[0]
    if entry:
        m = re.search(rf"def\s+{re.escape(entry)}\b.*", text, flags=re.S)
        if m:
            return m.group(0)
    m = re.search(r"def\s+\w+.*", text, flags=re.S)
    return m.group(0) if m else text


def extract_asserts(text: str) -> list[str]:
    """Pull standalone `assert ...` lines out of an LLM reply."""
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S)
    content = blocks[0] if blocks else text
    out = []
    for line in content.splitlines():
        s = line.strip()
        if s.startswith("assert "):
            out.append(s)
    return out


def _split_assert(line: str):
    """Split 'assert EXPR == EXPECTED' into (EXPR, EXPECTED) at top-level ==.

    If there is no top-level ==, returns (EXPR, None) meaning a truthiness
    check.
    """
    line = line.strip()
    if line.startswith("assert "):
        line = line[7:].strip()
    depth = 0
    for i, ch in enumerate(line):
        if ch in "([{":
            depth += 1
        elif ch in ")]}":
            depth -= 1
        elif ch == "=" and depth == 0:
            if i + 1 < len(line) and line[i + 1] == "=":
                return line[:i].strip(), line[i + 2:].strip()
    return (line, None) if line else (None, None)


def _run(code: str, tests: list[str]) -> tuple[bool, list]:
    """Run code against tests in a clean subprocess.

    Returns (ok, results) where results is a list of tuples
    (status, expr, actual, expected). status is one of OK, MISMATCH, ERROR,
    BADEXP, TIMEOUT.
    """
    if not code.strip():
        return False, [("ERROR", "", "empty solution", "")]
    lines = ["import sys", "results = []", "ok = True", "def _chk(expr, expected):",
             "    global ok",
             "    try:",
             "        actual = eval(expr)",
             "    except Exception as e:",
             "        results.append(('ERROR', repr(expr), str(e), ''))",
             "        ok = False",
             "        return",
             "    try:",
             "        exp = eval(expected)",
             "    except Exception as e:",
             "        results.append(('BADEXP', repr(expr), str(e), ''))",
             "        ok = False",
             "        return",
             "    if actual == exp:",
             "        results.append(('OK', repr(expr), repr(actual), repr(exp)))",
             "    else:",
             "        results.append(('MISMATCH', repr(expr), repr(actual), repr(exp)))",
             "        ok = False",
             "def _chk_bool(expr):",
             "    global ok",
             "    try:",
             "        val = eval(expr)",
             "    except Exception as e:",
             "        results.append(('ERROR', repr(expr), str(e), ''))",
             "        ok = False",
             "        return",
             "    if bool(val):",
             "        results.append(('OK', repr(expr), repr(val), 'True'))",
             "    else:",
             "        results.append(('MISMATCH', repr(expr), repr(val), 'True'))",
             "        ok = False"]
    for t in tests:
        expr, expected = _split_assert(t)
        if expr is None:
            continue
        if expected is None:
            lines.append(f"_chk_bool({expr!r})")
        else:
            lines.append(f"_chk({expr!r}, {expected!r})")
    lines.append("print('\\n'.join('|'.join(str(x) for x in r) for r in results))")
    lines.append("sys.exit(0 if ok else 1)")
    script = "\n".join(lines)

    with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False) as f:
        f.write(code + "\n\n" + script)
        path = f.name
    try:
        p = subprocess.run(
            [sys.executable, "-I", "-S", "-B", path],
            capture_output=True, text=True, timeout=8,
        )
        out = (p.stdout or "") + (p.stderr or "")
        results = []
        for ln in out.splitlines():
            parts = ln.split("|")
            if len(parts) >= 3 and parts[0] in ("OK", "MISMATCH", "ERROR", "BADEXP"):
                results.append((parts[0], parts[1], parts[2], parts[3] if len(parts) > 3 else ""))
        ok = all(r[0] == "OK" for r in results) and bool(results)
        return ok, results
    except subprocess.TimeoutExpired:
        return False, [("TIMEOUT", "", "timeout", "")]
    finally:
        os.unlink(path)


def _format_results(results: list) -> str:
    return "\n".join(
        "|".join(str(x) for x in r) for r in results[-8:]
    ) if results else "no diagnostics"


def run_code(code: str, tests: list[str]) -> tuple[bool, str]:
    """Execute code + tests; return (passed, diagnostics string)."""
    ok, results = _run(code, tests)
    return ok, _format_results(results)


def build_user(problem: dict, extra: str = "") -> str:
    user = (
        PROMPT.replace("{{PROMPT}}", problem["prompt"])
        .replace("{{ENTRY_POINT}}", problem["entry_point"])
        .replace("{{EXAMPLES}}", "\n".join(problem["example_tests"]))
    )
    if extra:
        user += "\n\n" + extra
    return user


PHASE1_REPAIR = (
    "Your previous solution did not pass the example test. "
    "Here is the diagnostic (each line: STATUS | call | actual | expected):\n\n"
    "```\n{err}\n```\n\n"
    "Carefully fix the function so it passes the example test. "
    "Watch for subtle issues: whitespace, exact ordering of results "
    "(e.g. for set operations the expected order is Python's "
    "`tuple(set(...) ^ set(...))` iteration order), boundary conditions, "
    "and return types. Reply with the complete corrected solution in a "
    "single ```python code block."
)


SELFTEST_GEN = (
    "You are helping to harden a Python solution against hidden tests.\n"
    "Here is the solution (it passes the given example test):\n\n"
    "```python\n{code}\n```\n\n"
    "Generate 6 additional assert test cases that stress edge cases likely to "
    "appear in hidden tests: boundary conditions (empty input, single element, "
    "minimum/maximum values), duplicates, negative numbers, zero, whitespace, "
    "exact ordering of returned sequences, and exact return types. Use the "
    "function name `{entry}` with varied inputs.\n"
    "CRITICAL: compute each expected value CAREFULLY and correctly according to "
    "the task's semantics. Do not invent expectations. Only assert things you "
    "are confident are correct.\n"
    "Reply with ONLY the assert statements, one per line, in a single "
    "```python code block. No commentary, no other code."
)


SELFTEST_REPAIR = (
    "Your solution passes the example test but FAILS an additional edge-case "
    "test that I ran against it. Here is the diagnostic "
    "(STATUS | call | actual | expected):\n\n"
    "```\n{err}\n```\n\n"
    "First, judge whether each failing edge-case test's EXPECTED value is "
    "actually correct per the task's semantics. If you believe a test's "
    "expected value is WRONG (a hallucinated expectation), say so in your "
    "reasoning and do NOT change your solution to match it. Only fix genuine "
    "bugs where the expected value is correct.\n"
    "Watch for exact ordering of returned sequences, boundary conditions, "
    "and return types. Reply with the complete corrected solution in a "
    "single ```python code block."
)


def solve(problem: dict, llm) -> str:
    example_tests = list(problem["example_tests"])
    entry = problem["entry_point"]
    code = ""
    best = ""
    last_error = ""

    # Phase 1: generate + repair against the example tests.
    for attempt in range(MAX_ATTEMPTS):
        if attempt == 0:
            user = build_user(problem)
        else:
            user = build_user(problem, extra=PHASE1_REPAIR.format(err=last_error))
        reply = llm([{"role": "user", "content": user}])
        code = extract_code(reply, entry)
        ok, last_error = run_code(code, example_tests)
        if ok:
            best = code
            break

    if not best:
        return code

    # Phase 2: self-generated edge-case hardening.
    gen_user = build_user(
        problem,
        extra=SELFTEST_GEN.format(code=best, entry=entry),
    )
    try:
        gen_reply = llm([{"role": "user", "content": gen_user}])
    except Exception:
        return best
    extra_tests = extract_asserts(gen_reply)
    extra_tests = [t for t in extra_tests if t.strip()][:8]
    if not extra_tests:
        return best

    # Run each self-test against the current solution. Only genuine
    # mismatches (where the call ran fine but produced a different value) are
    # treated as real edge cases to repair. ERRORs are dropped: they are
    # usually due to a badly-constructed test (wrong arity, typo) and repairing
    # against them could corrupt a correct solution.
    _, results = _run(best, extra_tests)
    mismatches = [r for r in results if r[0] == "MISMATCH"]
    if not mismatches:
        return best

    all_tests = example_tests + ["assert " + m[1] + " == " + m[3] for m in mismatches]
    selftest_err = _format_results(mismatches)

    for _ in range(MAX_SELFTEST_REPAIR):
        user = build_user(
            problem,
            extra=SELFTEST_REPAIR.format(err=selftest_err),
        )
        reply = llm([{"role": "user", "content": user}])
        candidate = extract_code(reply, entry)
        ok, selftest_err = run_code(candidate, all_tests)
        if ok and candidate.strip():
            best = candidate
            break
    return best
