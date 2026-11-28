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
import time

HERE = os.path.dirname(os.path.abspath(__file__))
with open(os.path.join(HERE, "prompt.md"), encoding="utf-8") as f:
    PROMPT = f.read()

_CODE_BLOCK = re.compile(r"```(?:python|py)?\s*\n?(.*?)```", re.I | re.S)


def _defines_entry(tree, entry_point: str) -> bool:
    """Check only real top-level definitions, not calls or nested helpers."""
    return bool(entry_point) and any(
        isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
        and node.name == entry_point for node in tree.body
    )


def _parsed_candidate(source: str, entry_point: str = ""):
    """Return a normalized source string when it parses, otherwise ``None``.

    When an entry point is known, prefer a snippet that actually defines it.
    This matters for responses containing a correct solution followed by a
    separate, syntactically valid test or usage snippet.
    """
    source = source.strip()
    if not source:
        return None
    try:
        tree = ast.parse(source)
    except (SyntaxError, ValueError, MemoryError, RecursionError):
        return None
    if entry_point and not _defines_entry(tree, entry_point):
        return None
    return source + "\n"


def extract_code(text: str, entry_point: str = "") -> str:
    """Extract the most relevant complete Python snippet from an LLM reply.

    Later fenced blocks are preferred because they are often corrections, but
    a test-only block must not displace the block defining the required entry
    point.  Un-fenced answers are also recovered from leading/trailing prose.
    """
    if not isinstance(text, str) or not text.strip():
        return ""
    blocks = _CODE_BLOCK.findall(text)
    if blocks:
        # First look specifically for the requested function across all blocks.
        if entry_point:
            for block in reversed(blocks):
                candidate = _parsed_candidate(block, entry_point)
                if candidate is not None:
                    return candidate
        # Retain a useful fallback for callers that do not supply an entry
        # point, and for malformed responses that the repair loop can fix.
        for block in reversed(blocks):
            candidate = _parsed_candidate(block)
            if candidate is not None:
                return candidate
        return blocks[-1].strip() + "\n"

    text = text.strip()
    candidate = _parsed_candidate(text, entry_point)
    if candidate is not None:
        return candidate
    candidate = _parsed_candidate(text)
    if candidate is not None and not entry_point:
        return candidate

    # Locate the beginning of un-fenced code.  If prose follows it, trim only
    # trailing lines until a complete parse is found (rather than discarding an
    # otherwise good answer).  The caps bound work on pathological responses.
    text = text[:100_000]
    starts = [m.start() for m in re.finditer(
        r"(?m)^(?:from\s+[\w.]+\s+import|import\s+[\w.]+|def\s+\w+\s*\(|class\s+\w+|@\w+)", text)]
    for start in starts:
        lines = text[start:].strip().splitlines()
        for end in range(len(lines), max(0, len(lines) - 80), -1):
            raw = "\n".join(lines[:end]).strip()
            candidate = _parsed_candidate(raw, entry_point)
            if candidate is not None:
                return candidate
        # With no known entry point, any complete program is acceptable.
        if not entry_point:
            raw = "\n".join(lines).strip()
            candidate = _parsed_candidate(raw)
            if candidate is not None:
                return candidate
    return text.strip() + "\n"


def _valid_source(code: str, entry_point: str) -> bool:
    if not code or len(code) > 100_000:
        return False
    try:
        tree = ast.parse(code)
    except (SyntaxError, ValueError, MemoryError, RecursionError):
        return False
    return _defines_entry(tree, entry_point)


def _same_program(first: str, second: str) -> bool:
    """Ignore formatting-only reviewer edits when deciding to adjudicate."""
    try:
        return ast.dump(ast.parse(first), include_attributes=False) == ast.dump(
            ast.parse(second), include_attributes=False)
    except (SyntaxError, ValueError, TypeError, MemoryError, RecursionError):
        return first.strip() == second.strip()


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

    # Generate and repair using only feedback from the supplied examples.
    for _ in range(4):
        if calls >= 6 or time.monotonic() - started > 68:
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
        # Continue from the newest valid repair: its feedback and code describe
        # the same attempt.  A passing candidate would already have broken out.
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
                "Do not omit the required function and do not hard-code only the example values."
            )},
        ]

    # Review can repair semantic errors invisible to one public example.  A
    # substantive rewrite of an already passing program is not automatically
    # trusted: both programs satisfy the same weak evidence, so adjudicate them.
    alternative = ""
    if best_code and calls < 6 and time.monotonic() - started < 62:
        review_prompt = (
            user + "\n\nCandidate solution:\n```python\n" + best_code +
            "\n```\nExecution feedback: " + best_feedback +
            "\n\nIndependently review this candidate against the exact task wording and example. "
            "Check reversed argument meanings, whitespace or empty-input handling, negative numbers, "
            "duplicates, and off-by-one errors. Prefer a minimal conventional implementation over "
            "speculative defensive logic. Never infer sorting or stable ordering from one sorted-looking "
            "example: pairs retain encounter order unless sorting is explicit, and set-based tasks should "
            "use the direct set operation without custom ordering. Make a change only for a concrete "
            "correctness reason; otherwise return the candidate unchanged. Return a complete solution "
            "in one Python code block, with no tests or explanation."
        )
        try:
            reply = _call(llm, [{"role": "user", "content": review_prompt}], max_tokens=2000)
            calls += 1
            candidate = extract_code(reply or "", entry)
            if _valid_source(candidate, entry):
                passed, feedback = (_run_examples(candidate, examples) if examples else (True, ""))
                if passed:
                    if not best_passed or _same_program(candidate, best_code):
                        best_code, best_passed, best_feedback = candidate, True, feedback
                    else:
                        alternative = candidate
                elif not best_passed:
                    last_feedback = feedback
        except Exception:
            pass

    # A fresh comparison is safer than silently accepting every reviewer edit.
    # It still has to define the entry point and pass all executable examples.
    if alternative and best_passed and calls < 6 and time.monotonic() - started < 70:
        judge_prompt = (
            user + "\n\nTwo different implementations pass the supplied example(s).\n"
            "Candidate A (the original):\n```python\n" + best_code +
            "\n```\nCandidate B (a proposed review revision):\n```python\n" + alternative +
            "\n```\nSelect the implementation that most accurately and generally follows the exact task "
            "wording and conventional Python semantics. Do not prefer B merely because it is newer, and "
            "do not invent requirements from incidental example values. If they are equivalent, select A. "
            "Return the complete selected implementation (A or B) in one Python code block, with no "
            "explanation or tests."
        )
        try:
            reply = _call(llm, [{"role": "user", "content": judge_prompt}], max_tokens=2200)
            calls += 1
            candidate = extract_code(reply or "", entry)
            if _valid_source(candidate, entry):
                passed, feedback = (_run_examples(candidate, examples) if examples else (True, ""))
                if passed:
                    best_code, best_feedback = candidate, feedback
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
                if passed or not _valid_source(best_code, entry):
                    best_code, best_passed, best_feedback = candidate, passed, feedback
        except Exception:
            pass

    return best_code
