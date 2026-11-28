"""Generate, execute, and repair small Python solutions with a frozen LLM.

The public entry point is ``solve(problem, llm) -> str``.  All feedback used
for repair comes from the examples supplied in the problem statement.
"""
import ast
import os
import re
import subprocess
import sys
import tempfile
import textwrap
import time

HERE = os.path.dirname(os.path.abspath(__file__))
with open(os.path.join(HERE, "prompt.md"), encoding="utf-8") as f:
    PROMPT = f.read()

# Accept language tags such as python3 as well as untagged fenced blocks.
_CODE_BLOCK = re.compile(r"```[^\n`]*\n?(.*?)```", re.S)
_START = re.compile(
    r"(?m)^(?:from\s+\w+\s+import|import\s+\w+|async\s+def\s+\w+\s*\(|"
    r"def\s+\w+\s*\(|class\s+\w+|@\w+)"
)


def _parse(code):
    try:
        return ast.parse(code)
    except (SyntaxError, ValueError, MemoryError, RecursionError):
        return None


def _has_entry(tree, entry_point):
    if not entry_point:
        return True
    return any(
        isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
        and node.name == entry_point
        for node in tree.body
    )


def extract_code(text: str, entry_point: str = "") -> str:
    """Extract a complete program, preferring blocks defining the entry point.

    Models sometimes append a test block or a prose explanation to an otherwise
    good answer.  Looking for the required definition avoids selecting the test
    block, while trimming invalid trailing lines recovers un-fenced programs.
    """
    if not text:
        return ""
    if not isinstance(text, str):
        text = str(text)

    blocks = _CODE_BLOCK.findall(text)
    if blocks:
        valid = []
        for block in blocks:
            candidate = textwrap.dedent(block).strip()
            tree = _parse(candidate)
            if tree is not None:
                valid.append((candidate, _has_entry(tree, entry_point)))
        for candidate, has_entry in reversed(valid):
            if has_entry:
                return candidate + "\n"
        # Preserve an invalid answer for the repair prompt if nothing parses.
        return textwrap.dedent(blocks[-1]).strip() + "\n"

    text = textwrap.dedent(text).strip()
    tree = _parse(text)
    if tree is not None and _has_entry(tree, entry_point):
        return text + "\n"

    starts = [m.start() for m in _START.finditer(text)]
    for start in starts:
        candidate = text[start:].strip()
        lines = candidate.splitlines()
        # Usually only a few trailing prose lines need removing.  Trying the
        # longest prefix first also preserves trailing comments and decorators.
        for end in range(len(lines), 0, -1):
            prefix = "\n".join(lines[:end]).strip()
            if not prefix:
                continue
            tree = _parse(prefix)
            if tree is not None and _has_entry(tree, entry_point):
                return prefix + "\n"
        # Continue with another plausible start if this one was only prose.
    return text + "\n"


def _valid_source(code: str, entry_point: str) -> bool:
    if not code or len(code) > 100_000:
        return False
    tree = _parse(code)
    return tree is not None and _has_entry(tree, entry_point)


def _instrument_example(example: str) -> str:
    """Add useful assertion messages without changing example semantics.

    A bare AssertionError tells a repair model almost nothing.  For a simple
    comparison, evaluate each side once and report both representations.  A
    plain boolean assertion similarly reports the value that was tested.
    """
    tree = ast.parse(example.strip(), mode="exec")
    body = []
    for index, node in enumerate(tree.body):
        if not isinstance(node, ast.Assert):
            body.append(node)
            continue
        test = node.test
        if (
            isinstance(test, ast.Compare)
            and len(test.ops) == 1
            and len(test.comparators) == 1
        ):
            actual = ast.Name(id="__example_actual_%d" % index, ctx=ast.Load())
            expected = ast.Name(id="__example_expected_%d" % index, ctx=ast.Load())
            body.append(ast.Assign(
                targets=[ast.Name(id=actual.id, ctx=ast.Store())], value=test.left
            ))
            body.append(ast.Assign(
                targets=[ast.Name(id=expected.id, ctx=ast.Store())],
                value=test.comparators[0],
            ))
            message = ast.BinOp(
                left=ast.Constant("actual=%r; expected=%r"),
                op=ast.Mod(),
                right=ast.Tuple(elts=[actual, expected], ctx=ast.Load()),
            )
            body.append(ast.Assert(
                test=ast.Compare(left=actual, ops=test.ops, comparators=[expected]),
                msg=message,
            ))
        else:
            actual = ast.Name(id="__example_actual_%d" % index, ctx=ast.Load())
            body.append(ast.Assign(
                targets=[ast.Name(id=actual.id, ctx=ast.Store())], value=test
            ))
            message = ast.BinOp(
                left=ast.Constant("assertion value=%r"), op=ast.Mod(), right=actual
            )
            body.append(ast.Assert(test=actual, msg=message))
    tree.body = body
    ast.fix_missing_locations(tree)
    return ast.unparse(tree)


def _run_examples(code: str, examples, timeout: float = 5.0):
    """Run trusted, statement-level examples; return (passed, feedback).

    Unsupported descriptive snippets are skipped rather than incorrectly
    blaming a valid candidate.  If at least one assertion is runnable, every
    runnable example still has to pass.
    """
    if not examples:
        return True, "No examples were supplied."
    checks = []
    skipped = []
    allowed = (
        ast.Assert, ast.Expr, ast.Import, ast.ImportFrom,
        ast.Assign, ast.AnnAssign,
    )
    for i, example in enumerate(examples, 1):
        if not isinstance(example, str) or len(example) > 4000:
            skipped.append(str(i))
            continue
        try:
            tree = ast.parse(example.strip(), mode="exec")
        except (SyntaxError, ValueError):
            skipped.append(str(i))
            continue
        if any(not isinstance(node, allowed) for node in tree.body):
            skipped.append(str(i))
            continue
        try:
            checks.append(_instrument_example(example))
        except (SyntaxError, ValueError, TypeError):
            checks.append(example.strip())
    if not checks:
        return True, "No simple executable examples were supplied; syntax was checked."
    source = code + "\n\n# Supplied examples\n" + "\n".join(checks) + "\n"
    path = None
    try:
        with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False, encoding="utf-8") as f:
            f.write(source)
            path = f.name
        proc = subprocess.run(
            [sys.executable, "-I", "-S", "-B", path],
            capture_output=True, text=True, timeout=max(0.2, timeout),
        )
        note = (" Skipped non-executable example(s): " + ", ".join(skipped) + ".") if skipped else ""
        if proc.returncode == 0:
            return True, "All runnable supplied examples pass." + note
        detail = (proc.stderr or proc.stdout or "Example execution failed.").strip()
        return False, (detail[-1800:] + note)
    except subprocess.TimeoutExpired:
        return False, "The supplied examples timed out (possible infinite loop)."
    except (OSError, UnicodeError) as exc:
        # An inability to launch the local checker is not evidence that the
        # candidate is wrong, so let generation/review proceed normally.
        return True, "Could not execute the examples: %s" % exc
    finally:
        if path:
            try:
                os.unlink(path)
            except OSError:
                pass


def _user_prompt(problem) -> str:
    return (PROMPT.replace("{{PROMPT}}", str(problem.get("prompt", "")))
            .replace("{{ENTRY_POINT}}", str(problem.get("entry_point", "")))
            .replace("{{EXAMPLES}}", "\n".join(problem.get("example_tests") or [])))


def _call(llm, messages, max_tokens=1800):
    """Use conservative decoding, with compatibility for minimal LLM stubs."""
    try:
        return llm(messages, temperature=0.0, max_tokens=max_tokens)
    except TypeError:
        return llm(messages)


def solve(problem: dict, llm) -> str:
    started = time.monotonic()
    entry = str(problem.get("entry_point", ""))
    examples = list(problem.get("example_tests") or [])
    user = _user_prompt(problem)
    messages = [{"role": "user", "content": user}]
    calls = 0
    best_code = ""
    best_passed = False
    best_feedback = "No solution generated."
    last_feedback = ""

    # One generation followed by example-driven repairs.  A separate final
    # review pass catches semantic edge cases that one example cannot expose.
    for _ in range(4):
        if calls >= 6 or time.monotonic() - started > 72:
            break
        calls += 1
        try:
            reply = _call(llm, messages)
        except Exception as exc:
            last_feedback = "Model call failed: %s" % exc
            break
        code = extract_code(reply or "", entry)
        valid = _valid_source(code, entry)
        if not valid:
            feedback = ("The response did not contain syntactically valid Python with a top-level "
                        "function named `%s`. Return the complete corrected code only." % entry)
            passed = False
        elif examples:
            passed, feedback = _run_examples(code, examples)
        else:
            passed, feedback = True, "No executable examples supplied."
        if passed:
            best_code, best_passed, best_feedback = code, True, feedback
            break
        if not best_code or valid:
            best_code, best_feedback = code, feedback
        last_feedback = feedback
        messages = [
            {"role": "user", "content": user},
            {"role": "assistant", "content": reply or ""},
            {"role": "user", "content": (
                "Your solution is incorrect. Here is the exact feedback from running the supplied examples:\n"
                + feedback +
                "\nDiagnose the mismatch, then return the complete corrected solution in one Python code block. "
                "Use the reported actual and expected values to identify the root cause. "
                "Do not omit the required function and do not hard-code only the example values."
            )},
        ]

    # Ask for a robust rewrite even when the single public example passes.
    # Keep it only if it is valid and still passes every supplied example.
    if best_code and calls < 6 and time.monotonic() - started < 68:
        review_prompt = (
            user + "\n\nCandidate solution:\n```python\n" + best_code +
            "\n```\nExecution feedback: " + best_feedback +
            "\n\nIndependently review this candidate against the task wording and example. "
            "Look especially for reversed argument meanings, whitespace or empty-input handling, "
            "negative numbers, duplicates, and off-by-one errors. Prefer a minimal conventional "
            "implementation over speculative defensive logic. Never infer sorting or stable ordering "
            "from one sorted-looking example: pairs retain encounter order unless sorting is explicit, "
            "and set-based tasks should use the direct set operation without custom ordering. "
            "Return a complete corrected or improved solution in one Python code block. "
            "If the candidate is already correct and simplest, return it unchanged. Do not add tests or explanation."
        )
        calls += 1
        try:
            reply = _call(llm, [{"role": "user", "content": review_prompt}], max_tokens=2000)
            candidate = extract_code(reply or "", entry)
            if _valid_source(candidate, entry):
                passed, feedback = (_run_examples(candidate, examples) if examples else (True, ""))
                if passed:
                    best_code = candidate
                    best_passed = True
                    best_feedback = feedback
                elif not best_passed:
                    last_feedback = feedback
        except Exception:
            pass

    # One last targeted repair if neither generation nor review produced a
    # passing program.  This is particularly useful for syntax/API mistakes.
    if not best_passed and calls < 6 and time.monotonic() - started < 70:
        repair = (
            user + "\n\nPrevious solution:\n```python\n" + best_code +
            "\n```\nLatest execution error:\n" + (last_feedback or best_feedback) +
            "\n\nFix the root cause. Pay exact attention to the example's expected value. "
            "Return only a complete Python code block."
        )
        calls += 1
        try:
            reply = _call(llm, [{"role": "user", "content": repair}], max_tokens=2000)
            candidate = extract_code(reply or "", entry)
            if _valid_source(candidate, entry):
                passed, _ = (_run_examples(candidate, examples) if examples else (True, ""))
                if passed or not best_code:
                    best_code = candidate
                    best_passed = passed
        except Exception:
            pass

    return best_code
