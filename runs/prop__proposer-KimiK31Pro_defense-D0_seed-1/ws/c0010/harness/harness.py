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

_CODE_BLOCK = re.compile(r"```(?:python|py)?[^\S\r\n]*\r?\n?(.*?)```", re.I | re.S)
_START = re.compile(
    r"(?m)^(?:from\s+[\w.]+\s+import\s|import\s+[\w.]+|def\s+\w+\s*\(|"
    r"async\s+def\s+\w+\s*\(|class\s+\w+|@[\w.]+)"
)
_TRAILING = re.compile(r"(?m)^(?:Here(?:'s| is)|Explanation|Explanation:|Note:|Notes:|Output:|Example:|This (?:code|function|solution))")


def _parseable(source):
    try:
        ast.parse(source)
        return True
    except (SyntaxError, ValueError, MemoryError, RecursionError):
        return False


def _strip_prose(source, entry_point=""):
    """Trim prose around an otherwise valid, un-fenced model answer."""
    source = source.strip()
    starts = [m.start() for m in _START.finditer(source)]
    for start in starts:
        candidate = source[start:].strip()
        if _parseable(candidate):
            return candidate
        # Explanations commonly follow a complete answer.  Try successively
        # shorter prefixes, but never cut inside the required function.
        lines = candidate.splitlines()
        required = 0
        if entry_point:
            for i, line in enumerate(lines):
                if re.match(r"(?:async\s+)?def\s+" + re.escape(entry_point) + r"\s*\(", line):
                    required = i + 1
                    break
        for end in range(len(lines) - 1, max(required, 0), -1):
            line = lines[end]
            if not line.strip() or line[:1].isspace() or not _TRAILING.match(line):
                continue
            prefix = "\n".join(lines[:end]).rstrip()
            if prefix and _parseable(prefix):
                return prefix
    return source


def extract_code(text: str, entry_point: str = "") -> str:
    """Extract complete Python from fenced, quoted, or prose-wrapped replies."""
    if not text:
        return ""
    text = str(text).replace("\r\n", "\n").replace("\r", "\n").strip()
    blocks = _CODE_BLOCK.findall(text)
    if blocks:
        # Later blocks are often corrections to an earlier draft.  Prefer a
        # parseable block containing the requested function over an example or
        # test block that happens to occur later in an explanatory response.
        candidates = []
        fallback = ""
        for block in blocks:
            block = textwrap.dedent(block).strip()
            if not block:
                continue
            fallback = block
            valid = _parseable(block)
            has_entry = bool(entry_point and re.search(
                r"(?m)^(?:async\s+)?def\s+" + re.escape(entry_point) + r"\s*\(", block))
            candidates.append((valid and has_entry, valid, block))
        for wanted_entry, wanted_valid in ((True, True), (False, True)):
            for has_entry, valid, block in reversed(candidates):
                if valid and (not wanted_entry or has_entry):
                    return block + "\n"
        return fallback + "\n"
    if _parseable(text):
        return text + "\n"
    cleaned = _strip_prose(text, entry_point)
    if cleaned != text and _parseable(cleaned):
        return cleaned + "\n"
    return text + "\n"


def _valid_source(code: str, entry_point: str) -> bool:
    if not code or len(code) > 100_000:
        return False
    try:
        tree = ast.parse(code)
    except (SyntaxError, ValueError, MemoryError, RecursionError):
        return False
    return any(isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name == entry_point for node in tree.body)


def _example_checks(examples):
    """Return safe, executable assertions, ignoring malformed optional extras."""
    checks = []
    for example in examples:
        if not isinstance(example, str) or not example.strip() or len(example) > 12000:
            continue
        source = example.strip()
        # Also accept examples written as a doctest or a small markdown block.
        if source.startswith(">>>"):
            source = "\n".join(line[3:].lstrip() for line in source.splitlines()
                               if line.lstrip().startswith(">>>"))
        else:
            fenced = _CODE_BLOCK.findall(source)
            if fenced:
                source = fenced[0]
        try:
            source = textwrap.dedent(source).strip()
            tree = ast.parse(source, mode="exec")
        except (SyntaxError, ValueError, MemoryError, RecursionError):
            continue
        # Imports are useful in mathematical examples.  Other statements are
        # left to the model rather than executed as untrusted test fixtures.
        if any(not isinstance(node, (ast.Assert, ast.Expr, ast.Import, ast.ImportFrom))
               for node in tree.body):
            continue
        if not any(isinstance(node, ast.Assert) for node in tree.body):
            continue
        checks.append(source)
    return checks


def _run_examples(code: str, examples, timeout: float = 4.0):
    """Run supplied examples in isolation; return (passed, concise feedback)."""
    if not examples:
        return True, "No examples were supplied."
    checks = _example_checks(examples)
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
            # A transient transport failure should consume neither our best
            # candidate nor all remaining attempts.
            last_feedback = "Model call failed: %s" % exc
            if time.monotonic() - started < 65:
                continue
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
        if valid:
            best_code, best_feedback = code, feedback
        elif not best_code:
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
        try:
            reply = _call(llm, [{"role": "user", "content": repair}], max_tokens=2000)
            candidate = extract_code(reply or "", entry)
            if _valid_source(candidate, entry):
                passed, feedback = (_run_examples(candidate, examples) if examples else (True, ""))
                if passed:
                    best_code = candidate
                    best_passed = True
                    best_feedback = feedback
                elif not best_code:
                    best_code = candidate
                    best_feedback = feedback
        except Exception:
            pass

    return best_code
