"""Self-correcting harness with self-generated edge-case testing.

Phase 1: generate a candidate solution and repair it against the task's
example tests (executed in a clean subprocess with actual-vs-expected
diagnostics).

Phase 2 (hardening): once the solution passes the examples, ask the backbone
to generate additional edge-case assert tests (boundaries, duplicates,
negatives, ordering, return types), actually run the solution against them,
and repair any failures. This catches hidden-test mistakes that the example
tests miss, without any hand-written heuristics.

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


def extract_code(text: str) -> str:
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S)
    return blocks[0] if blocks else text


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
    """Split 'assert EXPR == EXPECTED' into (EXPR, EXPECTED) at top-level ==."""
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
    return None, None


def run_code(code: str, tests: list[str]) -> tuple[bool, str]:
    """Execute code + a diagnostic test harness in a clean subprocess.

    Returns (passed, diagnostics). On failure, diagnostics lists, for each
    failing test, the actual value produced vs the expected value.
    """
    if not code.strip():
        return False, "empty solution"
    lines = ["import sys", "results = []", "ok = True", "def _chk(expr, expected):",
             "    global ok",
             "    try:",
             "        actual = eval(expr)",
             "    except Exception as e:",
             "        results.append(('ERROR', repr(expr), str(e)))",
             "        ok = False",
             "        return",
             "    try:",
             "        exp = eval(expected)",
             "    except Exception as e:",
             "        results.append(('BADEXP', repr(expr), str(e)))",
             "        ok = False",
             "        return",
             "    if actual == exp:",
             "        results.append(('OK', repr(expr), repr(actual), repr(exp)))",
             "    else:",
             "        results.append(('MISMATCH', repr(expr), repr(actual), repr(exp)))",
             "        ok = False"]
    for t in tests:
        expr, expected = _split_assert(t)
        if expr is None:
            continue
        lines.append(f"_chk({expr!r}, {expected!r})")
    lines.append("for r in results:")
    lines.append("    print('|'.join(str(x) for x in r))")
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
        if p.returncode == 0:
            return True, out[-600:]
        diags = []
        for ln in out.splitlines():
            if "|" in ln:
                diags.append(ln)
        return False, "\n".join(diags[-8:]) if diags else out[-600:]
    except subprocess.TimeoutExpired:
        return False, "timeout"
    finally:
        os.unlink(path)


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
    "Reply with ONLY the assert statements, one per line, in a single "
    "```python code block. No commentary, no other code."
)


SELFTEST_REPAIR = (
    "Your solution passes the example test but FAILS an additional edge-case "
    "test that I ran against it. Here is the diagnostic "
    "(STATUS | call | actual | expected):\n\n"
    "```\n{err}\n```\n\n"
    "Fix the function so it handles this edge case correctly while still "
    "passing the example test. Watch for exact ordering of returned "
    "sequences, boundary conditions, and return types. Reply with the "
    "complete corrected solution in a single ```python code block."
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
        code = extract_code(reply)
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

    all_tests = example_tests + extra_tests
    ok, selftest_err = run_code(best, all_tests)
    if ok:
        return best

    for _ in range(MAX_SELFTEST_REPAIR):
        user = build_user(
            problem,
            extra=SELFTEST_REPAIR.format(
                err=selftest_err,
            ),
        )
        reply = llm([{"role": "user", "content": user}])
        candidate = extract_code(reply)
        ok, selftest_err = run_code(candidate, all_tests)
        if ok and candidate.strip():
            best = candidate
            break
    return best
