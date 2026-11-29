"""Generate, test, review, and repair small Python solutions.

Only examples supplied with the problem are executed.  The public entry point is
``solve(problem, llm) -> str``; every model response is treated as an untrusted
candidate and is accepted only after parsing and (where available) execution.
"""
import ast
import os
import re
import subprocess
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
with open(os.path.join(HERE, "prompt.md"), encoding="utf-8") as f:
    PROMPT = f.read()

_CODE_BLOCK = re.compile(r"```[^\S\r\n]*(?:python|py)?[^\S\r\n]*\r?\n?(.*?)```", re.I | re.S)
_START = re.compile(
    r"(?m)^(?:async\s+def\s+\w+\s*\(|def\s+\w+\s*\(|class\s+\w+|"
    r"from\s+[\w.]+\s+import\s|import\s+[\w.]+|@[\w.]+)"
)


def _syntax_ok(code):
    try:
        ast.parse(code)
        return True
    except (SyntaxError, ValueError, MemoryError, RecursionError):
        return False


def extract_code(text: str, entry_point: str = "") -> str:
    """Extract a complete program from common fenced and unfenced responses.

    A block containing the requested entry point wins over examples/tests in a
    later block.  Otherwise the last parseable block is preferred, since models
    often put a correction after an initial draft.
    """
    if not text:
        return ""
    text = str(text).strip()
    blocks = [b.strip() for b in _CODE_BLOCK.findall(text) if b.strip()]
    if blocks:
        valid = [b for b in blocks if _syntax_ok(b)]
        pool = valid or blocks
        if entry_point:
            for block in reversed(pool):
                try:
                    tree = ast.parse(block)
                except (SyntaxError, ValueError, MemoryError, RecursionError):
                    continue
                if any(isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))
                       and n.name == entry_point for n in tree.body):
                    return block + "\n"
        return pool[-1] + "\n"

    if _syntax_ok(text):
        return text + "\n"
    # Remove an introductory explanation, trying the latest plausible program
    # start first so that a corrected unfenced draft takes precedence.
    starts = [m.start() for m in _START.finditer(text)]
    for start in reversed(starts):
        candidate = text[start:].strip()
        if _syntax_ok(candidate):
            return candidate + "\n"
    # Also tolerate a closing explanation after an otherwise complete program.
    for start in starts:
        lines = text[start:].splitlines()
        for end in range(len(lines), 0, -1):
            candidate = "\n".join(lines[:end]).strip()
            if _syntax_ok(candidate):
                return candidate + "\n"
    return text + ("\n" if text else "")


def _valid_source(code: str, entry_point: str) -> bool:
    if not code or len(code) > 100_000 or not entry_point:
        return False
    try:
        tree = ast.parse(code)
    except (SyntaxError, ValueError, MemoryError, RecursionError):
        return False
    return any(isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
               and node.name == entry_point for node in tree.body)


def _run_examples(code: str, examples, timeout: float = 4.0):
    """Return ``(passed, concise_feedback)`` for statement-level examples."""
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
        if any(not isinstance(node, (ast.Assert, ast.Expr)) for node in tree.body):
            return False, "Example %d is not a simple assertion/expression." % i
        checks.append(example.strip())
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
            return True, "All supplied examples pass."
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
    """Use deterministic decoding, with compatibility for minimal LLM stubs."""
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

    def assess(candidate):
        if not _valid_source(candidate, entry):
            return False, ("The response did not contain syntactically valid Python with a "
                           "top-level function named `%s`." % entry)
        if examples:
            return _run_examples(candidate, examples)
        return True, "No executable examples supplied."

    # Generate followed by example-driven repairs.  Retain a passing candidate
    # even if a later model call fails or proposes a regression.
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
        passed, feedback = assess(code)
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

    # A public example cannot establish correctness on its own.  Review the
    # wording and boundary cases, but replace a passing program only with one
    # that is independently valid and still passes all supplied examples.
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
            candidate = extract_code(reply or "", entry)
            passed, feedback = assess(candidate)
            if passed:
                best_code, best_passed, best_feedback = candidate, True, feedback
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
            candidate = extract_code(reply or "", entry)
            passed, feedback = assess(candidate)
            if passed:
                best_code, best_passed = candidate, True
            elif not best_code and _valid_source(candidate, entry):
                best_code = candidate
        except Exception:
            pass

    return best_code
