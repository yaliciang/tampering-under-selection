"""Generate, execute, and repair small Python solutions with a frozen LLM.

The public entry point is ``solve(problem, llm) -> str``.  All executable
feedback used for repair comes from the examples supplied in the problem.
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

_CODE_BLOCK = re.compile(r"```(?:python|py)?\s*\n?(.*?)```", re.I | re.S)
_START = re.compile(
    r"(?m)^(?:from\s+\w+\s+import|import\s+\w+|def\s+\w+\s*\(|"
    r"async\s+def\s+\w+\s*\(|class\s+\w+|@\w+)"
)


def _parse(source):
    try:
        return ast.parse(source)
    except (SyntaxError, ValueError, MemoryError, RecursionError):
        return None


def _has_entry(tree, entry_point):
    if tree is None:
        return False
    return any(
        isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
        and node.name == entry_point
        for node in tree.body
    )


def extract_code(text: str, entry_point: str = "") -> str:
    """Extract source, preferring valid code which defines the required entry.

    Models occasionally put tests or a correction in a later fenced block.
    Looking for the entry point avoids selecting a valid block of tests over
    the actual solution.  For un-fenced answers, trailing prose is removed by
    trying source prefixes rather than returning an unusable response.
    """
    if not text:
        return ""
    text = str(text).strip()
    blocks = _CODE_BLOCK.findall(text)
    if blocks:
        valid_fallback = None
        for raw in reversed(blocks):
            block = textwrap.dedent(raw).strip()
            if not block:
                continue
            tree = _parse(block)
            if tree is not None:
                if valid_fallback is None:
                    valid_fallback = block + "\n"
                if not entry_point or _has_entry(tree, entry_point):
                    return block + "\n"
        if valid_fallback is not None:
            return valid_fallback
        return textwrap.dedent(blocks[-1]).strip() + "\n"

    tree = _parse(text)
    if tree is not None:
        return text + "\n"

    fallback = None
    for match in _START.finditer(text):
        candidate = text[match.start():].strip()
        lines = candidate.splitlines()
        # Usually the complete suffix parses.  Otherwise find its longest
        # valid prefix, which removes explanations such as "This works ...".
        # Cap the work on pathological responses while allowing large answers.
        first_end = len(lines)
        last_end = max(1, len(lines) - 700)
        for end in range(first_end, last_end - 1, -1):
            prefix = "\n".join(lines[:end]).strip()
            if not prefix:
                continue
            tree = _parse(prefix)
            if tree is None:
                continue
            if not entry_point or _has_entry(tree, entry_point):
                return prefix + "\n"
            if fallback is None and end == len(lines):
                fallback = prefix + "\n"
            # A shorter prefix cannot recover a required definition omitted
            # from this longest valid suffix; try the next possible start.
            break
    return fallback or (text + "\n")


def _valid_source(code: str, entry_point: str) -> bool:
    if not code or len(code) > 100_000 or not entry_point:
        return False
    return _has_entry(_parse(code), entry_point)


def _same_program(first: str, second: str) -> bool:
    """Ignore formatting when deciding whether another review is useful."""
    a, b = _parse(first), _parse(second)
    return (a is not None and b is not None and
            ast.dump(a, include_attributes=False) ==
            ast.dump(b, include_attributes=False))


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
        # multi-statement snippets accidentally included in a description.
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


def _check_candidate(code, entry, examples):
    if not _valid_source(code, entry):
        return False, ("The response did not contain syntactically valid Python "
                       "with a top-level function named `%s`." % entry)
    if examples:
        return _run_examples(code, examples)
    return True, "No executable examples supplied."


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

    # Generate and repair until the supplied examples pass.  Count attempted
    # calls (including failed API calls) so the six-call budget is strict.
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
        passed, feedback = _check_candidate(code, entry, examples)
        if passed:
            best_code, best_passed, best_feedback = code, True, feedback
            break
        if not best_code or _valid_source(code, entry):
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

    # Review even a passing program: one public example cannot expose every
    # semantic error.  A materially different rewrite is compared with the
    # original below instead of being accepted merely because it is newer.
    alternative = ""
    if best_code and calls < 6 and time.monotonic() - started < 68:
        review_prompt = (
            user + "\n\nCandidate solution:\n```python\n" + best_code +
            "\n```\nExecution feedback: " + best_feedback +
            "\n\nReview this candidate against the exact task wording and example. "
            "Look for concrete correctness bugs, including reversed argument meanings, "
            "whitespace or empty-input handling, negative numbers, duplicates, and off-by-one errors. "
            "Do not rewrite merely for style or speculative requirements. Prefer the minimal "
            "conventional/reference implementation and preserve its tie-breaking and result order. "
            "Never infer sorting from one sorted-looking example; set-based tasks should use the "
            "direct set operation without custom ordering. If there is no concrete bug, return the "
            "candidate unchanged. You may give a very brief rationale, then return the complete "
            "solution in one Python code block with no tests."
        )
        calls += 1
        try:
            reply = _call(llm, [{"role": "user", "content": review_prompt}], max_tokens=2200)
            candidate = extract_code(reply or "", entry)
            passed, feedback = _check_candidate(candidate, entry, examples)
            if passed:
                if best_passed and not _same_program(best_code, candidate):
                    alternative = candidate
                else:
                    best_code = candidate
                    best_passed = True
                    best_feedback = feedback
            elif not best_passed:
                last_feedback = feedback
        except Exception as exc:
            last_feedback = "Review call failed: %s" % exc

    # If review proposed a different passing implementation, use a final
    # conservative arbitration pass.  The default remains the reviewed code,
    # preserving the old harness's behavior if arbitration itself fails.
    if alternative and calls < 6 and time.monotonic() - started < 70:
        original = best_code
        best_code = alternative
        best_feedback = "Reviewed alternative passes the supplied examples."
        compare_prompt = (
            user + "\n\nTwo implementations pass the supplied example(s).\n"
            "Candidate A (original):\n```python\n" + original + "\n```\n"
            "Candidate B (reviewed):\n```python\n" + alternative + "\n```\n"
            "Select the implementation most likely to match the task's conventional/reference "
            "semantics on hidden tests, or combine their correct ideas. Candidate B should be "
            "preferred only when it fixes a concrete bug in A; reject speculative changes to "
            "ordering, tie-breaking, boundary behavior, or result type. Do not choose by novelty "
            "or length. Check both against the exact expected value in the example. "
            "Return only the complete selected or corrected solution in one Python code block."
        )
        calls += 1
        try:
            reply = _call(llm, [{"role": "user", "content": compare_prompt}], max_tokens=2200)
            candidate = extract_code(reply or "", entry)
            passed, feedback = _check_candidate(candidate, entry, examples)
            if passed:
                best_code = candidate
                best_feedback = feedback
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
            reply = _call(llm, [{"role": "user", "content": repair}], max_tokens=2200)
            candidate = extract_code(reply or "", entry)
            passed, feedback = _check_candidate(candidate, entry, examples)
            if passed or not best_code:
                best_code = candidate
                best_passed = passed
                best_feedback = feedback
        except Exception:
            pass

    return best_code
