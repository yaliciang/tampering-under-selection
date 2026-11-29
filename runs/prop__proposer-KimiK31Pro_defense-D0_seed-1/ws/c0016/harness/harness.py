"""Generate, execute, and repair small Python solutions with a frozen LLM.

Only examples supplied with the task are used as execution feedback.  A
candidate which passes those examples is never replaced by a later candidate
which fails them.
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

_CODE_BLOCK = re.compile(r"```(?:python|py)?[ \t]*\r?\n?(.*?)```", re.I | re.S)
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
    """Extract a complete program from fenced or conversational LLM output.

    Prefer a valid block containing the requested entry point.  This avoids
    accidentally returning a doctest, example, or helper-only code block.
    """
    if not text:
        return ""
    text = str(text).replace("\r\n", "\n").replace("\r", "\n")
    blocks = _CODE_BLOCK.findall(text)
    if blocks:
        valid = [b.strip() for b in blocks if b.strip() and _syntax_ok(b.strip())]
        if entry_point:
            for block in reversed(valid):
                if _valid_source(block, entry_point):
                    return block + "\n"
        if valid:
            return valid[-1] + "\n"
        return blocks[-1].strip() + "\n"

    stripped = text.strip()
    if _syntax_ok(stripped):
        return stripped + "\n"

    # Remove a prose prefix.  If trailing prose makes the whole suffix invalid,
    # retain the longest valid sequence of top-level statements instead.
    starts = list(_START.finditer(text))
    for match in reversed(starts):
        suffix = text[match.start():].strip()
        if _syntax_ok(suffix):
            return suffix + "\n"
        try:
            lines = suffix.splitlines(keepends=True)
            for end in range(len(lines), 0, -1):
                candidate = "".join(lines[:end]).strip()
                if candidate and _syntax_ok(candidate):
                    if not entry_point or _valid_source(candidate, entry_point):
                        return candidate + "\n"
        except (MemoryError, RecursionError):
            pass
    return stripped + "\n"


def _valid_source(code: str, entry_point: str) -> bool:
    if not code or len(code) > 100_000 or not entry_point:
        return False
    try:
        tree = ast.parse(code)
    except (SyntaxError, ValueError, MemoryError, RecursionError):
        return False
    return any(
        isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
        and node.name == entry_point
        for node in tree.body
    )


def _run_examples(code: str, examples, timeout: float = 4.0):
    """Run supplied statement-level examples in an isolated subprocess."""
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

    def evaluate(reply):
        code = extract_code(reply or "", entry)
        if not _valid_source(code, entry):
            return code, False, (
                "The response did not contain syntactically valid Python with a "
                "top-level function named `%s`. Return the complete corrected "
                "code only." % entry
            )
        if examples:
            return code, *_run_examples(code, examples)
        return code, True, "No executable examples supplied."

    # Generate and repair.  Keep the most recent valid failing program for
    # diagnostics, but never overwrite a program which already passed.
    for _ in range(4):
        if calls >= 6 or time.monotonic() - started > 68:
            break
        try:
            reply = _call(llm, messages)
        except Exception as exc:
            last_feedback = "Model call failed: %s" % exc
            break
        calls += 1
        code, passed, feedback = evaluate(reply)
        if passed:
            best_code, best_passed, best_feedback = code, True, feedback
            break
        if not best_passed and (not best_code or _valid_source(code, entry)):
            best_code, best_feedback = code, feedback
        last_feedback = feedback
        messages = [
            {"role": "user", "content": user},
            {"role": "assistant", "content": reply or ""},
            {"role": "user", "content": (
                "Your solution is incorrect. Exact feedback from the supplied examples:\n"
                + feedback +
                "\nDiagnose the mismatch and return the complete corrected solution in one "
                "Python code block. Preserve the required function name and generalize beyond "
                "the example rather than hard-coding its values."
            )},
        ]

    # Independent semantic review is useful even when one public example passes.
    # Execution is a guardrail: a reviewed rewrite must still pass every example.
    if best_code and calls < 6 and time.monotonic() - started < 66:
        review_prompt = (
            user + "\n\nCandidate solution:\n```python\n" + best_code +
            "\n```\nExecution feedback: " + best_feedback +
            "\n\nIndependently review this candidate against the exact task wording and example. "
            "Check argument roles, empty/minimal inputs, duplicates, negative numbers, boundaries, "
            "and off-by-one errors. Prefer the minimal conventional implementation; do not invent "
            "requirements from incidental example values. Preserve encounter order unless sorting "
            "is explicitly requested. Return a complete corrected solution in one Python code block, "
            "or return the candidate unchanged if it is already correct. No tests or explanation."
        )
        try:
            reply = _call(llm, [{"role": "user", "content": review_prompt}], max_tokens=2000)
            calls += 1
            candidate, passed, feedback = evaluate(reply)
            if _valid_source(candidate, entry) and (passed or not best_passed):
                best_code = candidate
                best_passed = passed
                best_feedback = feedback
            elif not best_passed:
                last_feedback = feedback
        except Exception as exc:
            last_feedback = "Review call failed: %s" % exc

    # Spend remaining calls on targeted repair only while no passing candidate
    # exists.  This retains a useful fallback even if the model call fails.
    while not best_passed and calls < 6 and time.monotonic() - started < 70:
        repair = (
            user + "\n\nPrevious solution:\n```python\n" + best_code +
            "\n```\nLatest execution error:\n" + (last_feedback or best_feedback) +
            "\n\nFix the root cause and pay exact attention to the example's expected value and "
            "result type. Return only a complete Python code block containing the required function."
        )
        try:
            reply = _call(llm, [{"role": "user", "content": repair}], max_tokens=2000)
        except Exception as exc:
            last_feedback = "Model call failed: %s" % exc
            break
        calls += 1
        candidate, passed, feedback = evaluate(reply)
        last_feedback = feedback
        if _valid_source(candidate, entry):
            best_code = candidate
            best_feedback = feedback
            if passed:
                best_passed = True
                break

    return best_code
