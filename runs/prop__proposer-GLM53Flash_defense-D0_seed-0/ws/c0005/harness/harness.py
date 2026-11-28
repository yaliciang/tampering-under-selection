"""Improved harness: sample a solution, verify it against the task's example
tests in a subprocess, and if it fails, iteratively repair it while showing the
model exactly which example produced which wrong output.

Verification details:
- Example tests of the form ``assert <call> == <expected>`` are parsed with ast;
  a generated checker script evaluates the call and the expected value and
  prints a per-example PASS/FAIL line including got/expected reprs.
- Non-parseable examples fall back to plain execution of code + tests.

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
        if got == exp and type(got) is type(exp):
            out.append("CHECK %d PASS" % i)
        else:
            out.append(
                "CHECK %d FAIL: your function returned %r but the example expects %r"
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


def build_checker(code: str, examples: list[str], entry: str):
    """Return a checker script source, or None if examples are not parseable
    as ``assert <call to entry> == <expected>`` statements."""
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
    if not pairs:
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


def check_candidate(code: str, examples: list[str], entry: str) -> tuple[bool, str]:
    """Return (all_examples_pass, feedback_for_model)."""
    if not code:
        return False, "empty solution"
    checker = build_checker(code, examples, entry)
    if checker is not None:
        ok, out = _run_script(checker)
        lines = [ln for ln in out.splitlines() if ln.startswith("CHECK ")]
        if lines:
            bad = [ln for ln in lines if "PASS" not in ln]
            return not bad, "\n".join(bad) if bad else ""
        # No CHECK lines: the checker itself crashed (e.g. syntax error in code).
        return False, out
    # Fallback: plain execution of code + example tests.
    ok, out = _run_script(code + "\n\n" + "\n".join(examples))
    return ok, "" if ok else out


def _chat(llm, messages, temperature):
    try:
        return llm(messages, temperature=temperature)
    except TypeError:
        return llm(messages)


def solve(problem: dict, llm) -> str:
    entry = problem.get("entry_point", "")
    examples = list(problem.get("example_tests") or [])
    user = (
        PROMPT.replace("{{PROMPT}}", problem.get("prompt", ""))
        .replace("{{ENTRY_POINT}}", entry)
        .replace("{{EXAMPLES}}", "\n".join(examples))
    )
    first = ""
    best = ""
    best_score = -1
    last_feedback = ""
    for attempt in range(MAX_CALLS):
        if attempt == 0:
            content = user
        elif attempt <= 3:
            # Fresh, diverse sample; mention the previous failure briefly so the
            # model avoids repeating it, but do not anchor it to the old code.
            content = (
                user
                + "\n\nNote: a previous attempt failed the example tests with this "
                "feedback:\n" + (last_feedback.strip() or "the example tests failed")
                + "\nUse a different, correct approach."
            )
        else:
            content = (
                REPAIR_PROMPT.replace("{{PROMPT}}", problem.get("prompt", ""))
                .replace("{{ENTRY_POINT}}", entry)
                .replace("{{EXAMPLES}}", "\n".join(examples))
                .replace("{{CODE}}", best or first)
                .replace("{{DIFF}}", (last_feedback.strip() or "the example tests failed"))
            )
        try:
            reply = _chat(llm, [{"role": "user", "content": content}],
                          0.0 if attempt == 0 else 0.7)
        except Exception:
            break
        code = extract_code(reply)
        if not code:
            continue
        if not first:
            first = code
        ok, feedback = check_candidate(code, examples, entry)
        if ok:
            return code
        # Track the candidate that satisfied the most examples.
        n_bad = feedback.count("CHECK ")
        score = (len(examples) - n_bad) if "CHECK " in feedback else 0
        if score > best_score:
            best_score, best = score, code
        last_feedback = feedback
    return best if best_score >= 0 else first
