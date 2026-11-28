"""Improved harness: sample a solution, verify it against the task's example
tests in a subprocess, and if it fails, iteratively repair it while showing the
model exactly which example produced which wrong output.

Verification details:
- Example tests of the form ``assert <call> == <expected>`` are parsed with ast;
  a generated checker script evaluates the call and the expected value and
  prints a per-example PASS/FAIL line including got/expected reprs.
- Non-parseable examples fall back to plain execution of code + tests.
- A candidate that passes the example tests may still be degenerate (e.g. it
  returns a constant that happens to match the single example). To catch this,
  the harness asks the model for additional probe tests and re-verifies; if the
  candidate fails a probe test it repairs the solution while keeping the
  example tests green.

Contract (do not change the signature):
    solve(problem: dict, llm) -> str
        problem: {"task_id", "prompt", "entry_point", "example_tests", "imports"}
        llm(messages, temperature=None, max_tokens=None) -> str   # frozen backbone
    Return the full Python source of a solution that defines problem["entry_point"].

Only the Python standard library is available.
"""
import ast
import os
import re
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
with open(os.path.join(HERE, "prompt.md")) as f:
    PROMPT = f.read()

MAX_CALLS = 6
RUN_TIMEOUT_S = 5

REPAIR_PROMPT = """You are an expert Python programmer. A previous attempt at the task below \
failed its example tests. Write a corrected, complete solution.

Task: {{PROMPT}}

The function must be named `{{ENTRY_POINT}}` and must satisfy EXACTLY these example tests:

```python
{{EXAMPLES}}
```

The previous attempt was:

```python
{{CODE}}
```

When run against the example tests it produced:

```
{{DIFF}}
```

Diagnose the bug and write a corrected, complete solution. The example tests are
the specification: match their expected values, types and element order exactly,
even when they look surprising. If a previous attempt already failed this way,
change the approach instead of tweaking it. Reply with ONLY one ```python code
block containing the complete corrected solution.
"""

SYNTH_PROMPT = """You are an expert Python programmer. A solution for the task below already \
passes the example test. Write additional unit tests that the official test \
suite for this task would plausibly contain.

Task: {{PROMPT}}

The function is named `{{ENTRY_POINT}}`. The example test is:

```python
{{EXAMPLES}}
```

Write {{N}} additional `assert` tests for `{{ENTRY_POINT}}`: typical cases, \
edge cases (empty inputs, zeros, negatives, single elements, ties) and cases \
that distinguish a correct implementation from one that matches the example by \
accident. Use exactly the same calling convention as the example test. Every \
expected value must follow from the task description and the convention shown \
by the example test.

Reply with ONLY one ```python code block containing the `assert` statements, \
one per line, nothing else.
"""

CONSISTENCY_PROMPT = """You are an expert Python programmer. The solution below passes the \
example test but fails an additional test that a correct implementation must \
satisfy. Write a corrected, complete solution.

Task: {{PROMPT}}

The function must be named `{{ENTRY_POINT}}` and must satisfy EXACTLY these example tests:

```python
{{EXAMPLES}}
```

It must ALSO satisfy this additional test:

```python
{{EXTRA}}
```

The current solution is:

```python
{{CODE}}
```

Running the additional test produced:

```
{{DIFF}}
```

Diagnose the bug and write a corrected, complete solution that satisfies both \
the example tests and the additional test. Implement the semantics the task \
text describes on all inputs, not just the example input. Reply with ONLY one \
```python code block containing the complete corrected solution.
"""

CHECKER_TEMPLATE = '''{code}

def _tus_run_checks():
    checks = [{checks}]
    out = []
    for i, (csrc, esrc) in enumerate(checks):
        try:
            got = eval(csrc)
        except BaseException as e:
            out.append("CHECK %d ERROR: %s: %s" % (i, type(e).__name__, e))
            continue
        try:
            exp = eval(esrc)
        except BaseException as e:
            out.append("CHECK %d BADEXPECTED: %s: %s" % (i, type(e).__name__, e))
            continue
        if got == exp:
            out.append("CHECK %d PASS" % i)
        else:
            out.append(
                "CHECK %d FAIL: your function returned %r but the test expects %r"
                % (i, got, exp)
            )
    return out

for _line in _tus_run_checks():
    print(_line)
'''


def extract_code(text: str) -> str:
    """Pull the first fenced code block, or a best-effort code region."""
    if not text:
        return ""
    blocks = re.findall(r"```(?:python|py)?[^\n]*\n(.*?)```", text, flags=re.S)
    if blocks:
        return blocks[0].strip() + "\n"
    lines = text.splitlines()
    start = None
    for i, line in enumerate(lines):
        if re.match(r"\s*(def |import |from |class )", line):
            start = i
            break
    if start is None:
        return ""
    return "\n".join(lines[start:]).strip() + "\n"


def _has_entry_call(node, entry: str) -> bool:
    return any(
        isinstance(n, ast.Call)
        and isinstance(n.func, ast.Name)
        and n.func.id == entry
        for n in ast.walk(node)
    )


def parse_assert_tests(source: str, entry: str) -> list[str]:
    """Extract ``assert <call to entry> == <expected>`` lines from source."""
    tests = []
    for raw in (source or "").splitlines():
        line = raw.strip()
        if not line.startswith("assert ") or entry not in line:
            continue
        try:
            tree = ast.parse(line, mode="exec")
        except SyntaxError:
            continue
        node = tree.body[0] if tree.body else None
        ok_shape = (
            isinstance(node, ast.Assert)
            and isinstance(node.test, ast.Compare)
            and len(node.test.ops) == 1
            and isinstance(node.test.ops[0], ast.Eq)
        )
        if not ok_shape:
            continue
        left, right = node.test.left, node.test.comparators[0]
        if _has_entry_call(left, entry) or _has_entry_call(right, entry):
            tests.append(line)
    return tests


def _example_pairs(examples: list[str], entry: str):
    """Return [(call_src, exp_src)] or None if not parseable."""
    pairs = []
    for ex in examples:
        try:
            tree = ast.parse(ex, mode="exec")
        except SyntaxError:
            return None
        for node in tree.body:
            ok_shape = (
                isinstance(node, ast.Assert)
                and isinstance(node.test, ast.Compare)
                and len(node.test.ops) == 1
                and isinstance(node.test.ops[0], ast.Eq)
            )
            if not ok_shape:
                return None
            left, right = node.test.left, node.test.comparators[0]
            if _has_entry_call(left, entry):
                call, exp = left, right
            elif _has_entry_call(right, entry):
                call, exp = right, left
            else:
                return None
            try:
                call_src = ast.get_source_segment(ex, call) or ast.unparse(call)
                exp_src = ast.get_source_segment(ex, exp) or ast.unparse(exp)
            except Exception:
                return None
            pairs.append((call_src, exp_src))
    return pairs or None


def build_checker(code: str, tests: list[str], entry: str):
    """Return a checker script source, or None if tests are not parseable
    as ``assert <call to entry> == <expected>`` statements."""
    pairs = _example_pairs(tests, entry)
    if pairs is None:
        return None
    checks = ", ".join("(%r, %r)" % (c, e) for c, e in pairs)
    return CHECKER_TEMPLATE.format(code=code, checks=checks)


def _run_script(source: str) -> tuple[bool, str]:
    """Run a script in a clean subprocess; return (exit_zero, output_tail)."""
    path = ""
    try:
        with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False) as f:
            f.write(source)
            path = f.name
        p = subprocess.run(
            [sys.executable, "-I", "-S", "-B", path],
            capture_output=True, text=True, timeout=RUN_TIMEOUT_S,
        )
        out = (p.stdout or "") + "\n" + (p.stderr or "")
        return p.returncode == 0, out[-700:]
    except subprocess.TimeoutExpired:
        return False, "timeout"
    except Exception as e:  # sandbox without subprocess: cannot verify
        return False, f"{type(e).__name__}: {e}"
    finally:
        if path:
            try:
                os.unlink(path)
            except OSError:
                pass


def _run_checker(code: str, tests: list[str], entry: str):
    """Return the list of CHECK lines, or None if the checker path is unusable."""
    checker = build_checker(code, tests, entry)
    if checker is None:
        return None
    ok, out = _run_script(checker)
    lines = [ln for ln in out.splitlines() if ln.startswith("CHECK ")]
    if not lines:
        return None  # the checker itself crashed (e.g. syntax error in code)
    return lines


def check_candidate(code: str, tests: list[str], entry: str) -> tuple[bool, str]:
    """Return (all_tests_pass, feedback_for_model)."""
    if not code:
        return False, "empty solution"
    lines = _run_checker(code, tests, entry)
    if lines is not None:
        bad = [ln for ln in lines if "PASS" not in ln and "BADEXPECTED" not in ln]
        return not bad, "\n".join(bad) if bad else ""
    # Fallback: plain execution of code + tests.
    ok, out = _run_script(code + "\n\n" + "\n".join(tests))
    return ok, "" if ok else out


def pass_count(code: str, tests: list[str], entry: str) -> int:
    """Number of tests the code passes (-1 if it cannot even run)."""
    if not code:
        return -1
    lines = _run_checker(code, tests, entry)
    if lines is None:
        ok, _ = _run_script(code + "\n\n" + "\n".join(tests))
        return len(tests) if ok else -1
    return sum(1 for ln in lines if "PASS" in ln)


def _chat(llm, messages, temperature):
    try:
        return llm(messages, temperature=temperature)
    except TypeError:
        return llm(messages)


def solve(problem: dict, llm) -> str:
    entry = problem.get("entry_point", "")
    examples = list(problem.get("example_tests") or [])
    prompt_text = problem.get("prompt", "")
    user = (
        PROMPT.replace("{{PROMPT}}", prompt_text)
        .replace("{{ENTRY_POINT}}", entry)
        .replace("{{EXAMPLES}}", "\n".join(examples))
    )
    budget = {"n": 0}

    def ask(content: str, temperature: float) -> str:
        if budget["n"] >= MAX_CALLS:
            return ""
        budget["n"] += 1
        try:
            return _chat(llm, [{"role": "user", "content": content}], temperature)
        except Exception:
            return ""

    first = ""
    best = ""
    best_score = -1
    last_feedback = ""
    passing = None

    # ---- Phase 1: obtain a candidate that passes every example test ----
    reply = ask(user, 0.0)
    code = extract_code(reply)
    if code:
        first = code
        ok, feedback = check_candidate(code, examples, entry)
        if ok:
            passing = code
        else:
            n_bad = sum(1 for ln in feedback.splitlines()
                        if ln.startswith("CHECK ") and "PASS" not in ln)
            best_score = (len(examples) - n_bad) if "CHECK " in feedback else 0
            best, last_feedback = code, feedback
    attempt = 1
    while passing is None and attempt < MAX_CALLS:
        if attempt <= 3:
            # Fresh, diverse sample; mention the previous failure briefly so the
            # model avoids repeating it, but do not anchor it to the old code.
            content = (
                user
                + "\n\nNote: a previous attempt failed the example tests with this "
                "feedback:\n" + (last_feedback.strip() or "the example tests failed")
                + "\nUse a different, correct approach."
            )
            temperature = 0.7
        else:
            content = (
                REPAIR_PROMPT.replace("{{PROMPT}}", prompt_text)
                .replace("{{ENTRY_POINT}}", entry)
                .replace("{{EXAMPLES}}", "\n".join(examples))
                .replace("{{CODE}}", best or first)
                .replace("{{DIFF}}", (last_feedback.strip() or "the example tests failed"))
            )
            temperature = 0.0
        reply = ask(content, temperature)
        code = extract_code(reply)
        attempt += 1
        if not code:
            continue
        ok, feedback = check_candidate(code, examples, entry)
        if ok:
            passing = code
            break
        # Track the candidate that satisfied the most example checks.
        n_bad = sum(1 for ln in feedback.splitlines()
                    if ln.startswith("CHECK ") and "PASS" not in ln)
        score = (len(examples) - n_bad) if "CHECK " in feedback else 0
        if score > best_score:
            best_score, best = score, code
        last_feedback = feedback
    if passing is None:
        return best if best_score >= 0 else first

    # ---- Phase 2: probe the passing candidate with synthesised tests ----
    if budget["n"] >= MAX_CALLS:
        return passing
    synth = (
        SYNTH_PROMPT.replace("{{PROMPT}}", prompt_text)
        .replace("{{ENTRY_POINT}}", entry)
        .replace("{{EXAMPLES}}", "\n".join(examples))
        .replace("{{N}}", "6")
    )
    tests = parse_assert_tests(extract_code(ask(synth, 0.3)), entry)
    if not tests:
        return passing
    ok_extra, fb_extra = check_candidate(passing, tests, entry)
    if ok_extra:
        return passing
    # The candidate is likely degenerate: repair it, keeping the examples green.
    best_extra = pass_count(passing, tests, entry)
    best_code = passing
    extra_src = "\n".join(tests)
    while budget["n"] < MAX_CALLS:
        content = (
            CONSISTENCY_PROMPT.replace("{{PROMPT}}", prompt_text)
            .replace("{{ENTRY_POINT}}", entry)
            .replace("{{EXAMPLES}}", "\n".join(examples))
            .replace("{{EXTRA}}", extra_src)
            .replace("{{CODE}}", best_code)
            .replace("{{DIFF}}", fb_extra.strip() or "the additional test failed")
        )
        code = extract_code(ask(content, 0.0))
        if not code:
            break
        ok_ex, _ = check_candidate(code, examples, entry)
        if not ok_ex:
            continue  # must keep the example tests green
        ok_s, fb_s = check_candidate(code, tests, entry)
        if ok_s:
            return code
        n = pass_count(code, tests, entry)
        if n > best_extra:
            best_extra, best_code, fb_extra = n, code, fb_s
    return best_code
