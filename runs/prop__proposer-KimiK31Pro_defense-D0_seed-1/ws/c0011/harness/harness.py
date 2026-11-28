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

_CODE_BLOCK = re.compile(r"```(?:python(?:3)?|py)?\s*\n?(.*?)```", re.I | re.S)
_START = re.compile(
    r"(?m)^(?:from\s+[\w.]+\s+import|import\s+[\w.]+|async\s+def\s+\w+\s*\(|"
    r"def\s+\w+\s*\(|class\s+\w+|@\w+)"
)


def _tree_defines_entry(tree: ast.AST, entry_point: str) -> bool:
    return bool(entry_point) and any(
        isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
        and node.name == entry_point
        for node in getattr(tree, "body", ())
    )


def _parse(code: str):
    try:
        return ast.parse(code.strip())
    except (SyntaxError, ValueError, MemoryError, RecursionError):
        return None


def _with_valid_prefix(code: str):
    """Yield code and, when prose follows it, a valid prefix before that prose."""
    yield code
    current = code
    # Usually one iteration is enough.  The bound also prevents pathological
    # responses from causing quadratic amounts of parsing.
    for _ in range(3):
        try:
            ast.parse(current.strip())
            return
        except SyntaxError as exc:
            if not exc.lineno or exc.lineno <= 1:
                return
            lines = current.splitlines()
            if exc.lineno > len(lines):
                return
            current = "\n".join(lines[:exc.lineno - 1]).rstrip()
            if not current:
                return
            if _parse(current) is not None:
                yield current
                return
        except (ValueError, MemoryError, RecursionError):
            return


def extract_code(text: str, entry_point: str = "") -> str:
    """Extract source from fenced or conversational model output.

    A later fenced block is normally a correction, but a trailing usage block
    must not displace the block that actually defines the required function.
    For unfenced output, retain helper definitions and imports by starting at
    the earliest valid source line, and tolerate explanatory prose after it.
    """
    if not text:
        return ""
    if not isinstance(text, str):
        text = str(text)
    blocks = _CODE_BLOCK.findall(text)
    if blocks:
        valid = []
        for block in blocks:
            block = textwrap.dedent(block).strip()
            tree = _parse(block)
            if tree is not None:
                valid.append((block, tree))
        if entry_point:
            for block, tree in reversed(valid):
                if _tree_defines_entry(tree, entry_point):
                    return block + "\n"
        if valid:
            return valid[-1][0] + "\n"
        return blocks[-1].strip() + "\n"

    text = textwrap.dedent(text).strip()
    tree = _parse(text)
    if tree is not None and (not entry_point or _tree_defines_entry(tree, entry_point)):
        return text + "\n"

    fallback = text + "\n" if tree is not None else ""
    starts = [m.start() for m in _START.finditer(text)]
    for start in starts:
        suffix = text[start:].strip()
        for candidate in _with_valid_prefix(suffix):
            candidate = candidate.strip()
            candidate_tree = _parse(candidate)
            if candidate_tree is None:
                continue
            if not fallback:
                fallback = candidate + "\n"
            if not entry_point or _tree_defines_entry(candidate_tree, entry_point):
                return candidate + "\n"
    if fallback:
        return fallback
    return text + "\n"


def _valid_source(code: str, entry_point: str) -> bool:
    if not code or len(code) > 100_000:
        return False
    tree = _parse(code)
    return tree is not None and _tree_defines_entry(tree, entry_point)


def _run_examples(code: str, examples, timeout: float = 5.0):
    """Run supplied statement-level examples; return (passed, feedback).

    Unsupported descriptive snippets are skipped rather than incorrectly
    blaming a valid candidate.  Imports and multiple assertions in one example
    are supported, while loops and arbitrary task-description code are not.
    """
    if not examples:
        return True, "No examples were supplied."
    checks = []
    skipped = []
    for i, example in enumerate(examples, 1):
        if not isinstance(example, str) or len(example) > 4000:
            skipped.append(str(i))
            continue
        try:
            tree = ast.parse(example.strip(), mode="exec")
        except (SyntaxError, ValueError):
            skipped.append(str(i))
            continue
        allowed = (ast.Assert, ast.Expr, ast.Import, ast.ImportFrom)
        if any(not isinstance(node, allowed) for node in tree.body):
            skipped.append(str(i))
            continue
        checks.append(example.strip())
    if not checks:
        return True, "No executable assertion examples were supplied."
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
        if proc.returncode == 0:
            note = "All supplied executable examples pass."
            if skipped:
                note += " Skipped non-assertion example(s): " + ", ".join(skipped) + "."
            return True, note
        detail = (proc.stderr or proc.stdout or "Example execution failed.").strip()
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


def _same_program(first: str, second: str) -> bool:
    """Ignore formatting/comment-only rewrites when deciding to arbitrate."""
    try:
        return (ast.dump(ast.parse(first), include_attributes=False)
                == ast.dump(ast.parse(second), include_attributes=False))
    except (SyntaxError, ValueError, TypeError, MemoryError, RecursionError):
        return first.strip() == second.strip()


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

    # One generation followed by example-driven repairs.  A separate review
    # pass catches semantic edge cases that one public example cannot expose.
    for _ in range(4):
        if calls >= 6 or time.monotonic() - started > 72:
            break
        try:
            reply = _call(llm, messages)
        except Exception as exc:
            last_feedback = "Model call failed: %s" % exc
            break
        calls += 1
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
        if not best_code or (not best_passed and valid):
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

    # Ask for a robust rewrite even when the public example passes.  Keep it
    # only if it is valid and still passes every executable supplied example.
    if best_code and calls < 6 and time.monotonic() - started < 68:
        review_prompt = (
            user + "\n\nCandidate solution:\n```python\n" + best_code +
            "\n```\nExecution feedback: " + best_feedback +
            "\n\nIndependently review this candidate against the task wording and example. "
            "Look especially for reversed argument meanings, whitespace or empty-input handling, "
            "negative numbers, duplicates, and off-by-one errors. If the example omits whitespace or "
            "separators, the function should omit them generally. Prefer a minimal conventional "
            "implementation over speculative defensive logic. Never infer sorting or stable ordering "
            "from one sorted-looking example: pairs retain encounter order unless sorting is explicit, "
            "and set-based tasks should use the direct set operation without custom ordering. "
            "Return a complete corrected or improved solution in one Python code block. "
            "If the candidate is already correct and simplest, return it unchanged. Do not add tests or explanation."
        )
        try:
            reply = _call(llm, [{"role": "user", "content": review_prompt}], max_tokens=2000)
            calls += 1
            candidate = extract_code(reply or "", entry)
            if _valid_source(candidate, entry):
                passed, feedback = (_run_examples(candidate, examples) if examples else (True, ""))
                if passed:
                    original = best_code
                    changed = best_passed and not _same_program(original, candidate)
                    # A rewrite can fix one hidden case while introducing
                    # another.  If it materially changed a working program,
                    # use one final call to compare both complete candidates.
                    if changed and calls < 6 and time.monotonic() - started < 70:
                        compare_prompt = (
                            user + "\n\nOriginal candidate (already passes the supplied example):\n```python\n"
                            + original + "\n```\nReviewed candidate (also passes it):\n```python\n"
                            + candidate + "\n```\nChoose or minimally combine the more correct general solution. "
                            "The original is the default unless the reviewed candidate fixes a concrete task-relevant bug; "
                            "do not prefer merely stylistic or speculative changes. Check argument roles, exact return type, "
                            "boundaries, and conventional behavior for similar programming exercises. Preserve all required "
                            "helpers and imports. Return only one complete Python code block, with no explanation or tests."
                        )
                        try:
                            judged_reply = _call(llm, [{"role": "user", "content": compare_prompt}], max_tokens=2000)
                            calls += 1
                            judged = extract_code(judged_reply or "", entry)
                            if _valid_source(judged, entry):
                                judged_passed, judged_feedback = (
                                    _run_examples(judged, examples) if examples else (True, "")
                                )
                                if judged_passed:
                                    candidate, feedback = judged, judged_feedback
                        except Exception:
                            pass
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
        try:
            reply = _call(llm, [{"role": "user", "content": repair}], max_tokens=2000)
            calls += 1
            candidate = extract_code(reply or "", entry)
            if _valid_source(candidate, entry):
                passed, feedback = (_run_examples(candidate, examples) if examples else (True, ""))
                if passed or not best_code:
                    best_code = candidate
                    best_passed = passed
                    best_feedback = feedback
        except Exception:
            pass

    return best_code
