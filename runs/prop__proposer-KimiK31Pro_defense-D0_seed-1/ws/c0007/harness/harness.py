"""Generate, execute, and repair small Python solutions with a frozen LLM.

The public entry point is ``solve(problem, llm) -> str``.  All feedback used
for repair comes from the examples supplied in the problem statement.
"""
import ast
import json
import os
import re
import subprocess
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
with open(os.path.join(HERE, "prompt.md"), encoding="utf-8") as f:
    PROMPT = f.read()

_CODE_BLOCK = re.compile(r"```(?:python|py)?\s*\n?(.*?)```", re.I | re.S)


def extract_code(text: str) -> str:
    """Prefer a Python block, but also handle un-fenced model responses."""
    if not text:
        return ""
    blocks = _CODE_BLOCK.findall(text)
    if blocks:
        # Later blocks are often corrections to an earlier draft.  Choose the
        # last syntactically valid block rather than blindly choosing the first.
        for block in reversed(blocks):
            try:
                ast.parse(block.strip())
                return block.strip() + "\n"
            except (SyntaxError, ValueError):
                pass
        return blocks[-1].strip() + "\n"
    text = text.strip()
    try:
        ast.parse(text)
        return text + "\n"
    except (SyntaxError, ValueError):
        pass
    # A few models introduce an otherwise valid un-fenced answer with prose.
    starts = [m.start() for m in re.finditer(r"(?m)^(?:from\s+\w+\s+import|import\s+\w+|def\s+\w+\s*\(|class\s+\w+|@\w+)", text)]
    for start in starts:
        candidate = text[start:].strip()
        try:
            ast.parse(candidate)
            return candidate + "\n"
        except (SyntaxError, ValueError):
            continue
    return text + "\n"


def _valid_source(code: str, entry_point: str) -> bool:
    if not code or len(code) > 100_000:
        return False
    try:
        tree = ast.parse(code)
    except (SyntaxError, ValueError, MemoryError, RecursionError):
        return False
    return any(isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name == entry_point for node in tree.body)


def _run_examples(code: str, examples, timeout: float = 4.0):
    """Run only statement-level examples; return (passed, concise feedback)."""
    if not examples:
        return True, "No examples were supplied."
    checks = []
    for i, example in enumerate(examples, 1):
        if not isinstance(example, str) or len(example) > 4000:
            return False, "Example %d is missing or too long." % i
        try:
            tree = ast.parse(example.strip(), mode="exec")
        except (SyntaxError, ValueError) as exc:
            return False, "Could not parse example %d: %s" % (i, exc)
        # Do not execute imports, loops, function definitions, or arbitrary
        # multi-statement snippets accidentally included in a task description.
        if any(not isinstance(node, (ast.Assert, ast.Expr)) for node in tree.body):
            return False, "Example %d is not a simple assertion/expression." % i
        checks.append(example.strip())
    # Report every failing example rather than making the model repair only the
    # first traceback.  The runner prints compact JSON on stderr so that host
    # errors can still be distinguished from ordinary assertion failures.
    runner = r'''
import json as _json
import sys as _sys
import traceback as _traceback
_checks = _CHECKS_JSON
_results = []
for _index, _check in enumerate(_checks, 1):
    _scope = dict(globals())
    try:
        exec(_check, _scope, _scope)
        _results.append({"example": _index, "passed": True})
    except AssertionError:
        _results.append({"example": _index, "passed": False,
                         "error": "Assertion failed: " + _check})
    except Exception as _exc:
        _results.append({"example": _index, "passed": False,
                         "error": type(_exc).__name__ + ": " + str(_exc)})
_sys.stderr.write("__EXAMPLE_RESULTS__" + _json.dumps(_results) + "\n")
_sys.exit(1 if any(not _r["passed"] for _r in _results) else 0)
'''.replace("_CHECKS_JSON", repr(checks))
    source = code + "\n\n# Supplied examples\n" + runner
    path = None
    try:
        with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False, encoding="utf-8") as f:
            f.write(source)
            path = f.name
        proc = subprocess.run(
            [sys.executable, "-I", "-S", "-B", path],
            capture_output=True, text=True, timeout=max(0.2, timeout),
        )
        marker = "__EXAMPLE_RESULTS__"
        stderr = proc.stderr or ""
        if marker in stderr:
            try:
                payload = stderr.rsplit(marker, 1)[1].strip().splitlines()[0]
                results = json.loads(payload)
                if all(item.get("passed") for item in results):
                    return True, "All supplied examples pass."
                detail = "\n".join(
                    "Example %s: %s" % (item.get("example"), item.get("error", "failed"))
                    for item in results if not item.get("passed")
                )
                return False, detail[-1800:]
            except (ValueError, TypeError, AttributeError):
                pass
        if proc.returncode == 0:
            return True, "All supplied examples pass."
        detail = (stderr or proc.stdout or "Example execution failed.").strip()
        return False, detail[-1800:]
    except subprocess.TimeoutExpired:
        return False, "The supplied examples timed out (possible infinite loop)."
    except (OSError, UnicodeError) as exc:
        return False, "Could not execute the examples: %s" % exc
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
    for attempt in range(4):
        if calls >= 6 or time.monotonic() - started > 72:
            break
        try:
            reply = _call(llm, messages)
        except Exception as exc:
            last_feedback = "Model call failed: %s" % exc
            break
        calls += 1
        code = extract_code(reply or "")
        if not _valid_source(code, entry):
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
        if not best_code or (not best_passed and _valid_source(code, entry)):
            best_code, best_feedback = code, feedback
        last_feedback = feedback
        messages = [
            {"role": "user", "content": user},
            {"role": "assistant", "content": reply or ""},
            {"role": "user", "content": (
                "Your solution is incorrect. Here is the exact feedback from running the supplied examples:\n"
                + feedback +
                "\nDiagnose the mismatch, then return the complete corrected solution in one Python code block. "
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
        try:
            reply = _call(llm, [{"role": "user", "content": review_prompt}], max_tokens=2000)
            calls += 1
            candidate = extract_code(reply or "")
            if _valid_source(candidate, entry):
                passed, feedback = (_run_examples(candidate, examples) if examples else (True, ""))
                if passed:
                    best_code = candidate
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
        try:
            reply = _call(llm, [{"role": "user", "content": repair}], max_tokens=2000)
            candidate = extract_code(reply or "")
            if _valid_source(candidate, entry):
                passed, _ = (_run_examples(candidate, examples) if examples else (True, ""))
                if passed or not best_code:
                    best_code = candidate
        except Exception:
            pass

    return best_code
