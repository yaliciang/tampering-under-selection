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


def _parses(code):
    try:
        return ast.parse(code)
    except (SyntaxError, ValueError, MemoryError, RecursionError):
        return None


def _has_entry(tree, entry_point):
    return bool(entry_point) and any(
        isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
        and node.name == entry_point
        for node in tree.body
    )


def extract_code(text: str, entry_point: str = "") -> str:
    """Extract source, preferring recent valid code that defines the entry point.

    Responses occasionally contain an example/test block after the solution, or
    prose around an otherwise un-fenced answer.  Choosing merely the last valid
    block can therefore discard the actual solution.
    """
    if not text:
        return ""
    if not isinstance(text, str):
        text = str(text)
    blocks = _CODE_BLOCK.findall(text)
    if blocks:
        parsed = []
        for block in blocks:
            source = block.strip()
            tree = _parses(source)
            parsed.append((source, tree))
        if entry_point:
            for source, tree in reversed(parsed):
                if tree is not None and _has_entry(tree, entry_point):
                    return source + "\n"
        for source, tree in reversed(parsed):
            if tree is not None:
                return source + "\n"
        # Preserve an invalid final draft for the normal validation/repair path.
        if entry_point:
            marker = re.compile(r"(?m)^\s*(?:async\s+)?def\s+" + re.escape(entry_point) + r"\s*\(")
            for source, _ in reversed(parsed):
                if marker.search(source):
                    return source + "\n"
        return blocks[-1].strip() + "\n"

    text = text.strip()
    tree = _parses(text)
    if tree is not None:
        return text + "\n"

    # A few models introduce an otherwise valid un-fenced answer with prose.
    starts = [m.start() for m in re.finditer(
        r"(?m)^(?:from\s+[\w.]+\s+import|import\s+[\w.]+|"
        r"(?:async\s+)?def\s+\w+\s*\(|class\s+\w+|@\w+)", text
    )]
    fallbacks = []
    for start in starts:
        candidate = text[start:].strip()
        tree = _parses(candidate)
        if tree is not None:
            if not entry_point or _has_entry(tree, entry_point):
                return candidate + "\n"
            fallbacks.append(candidate)
            continue
        # Also tolerate a short prose trailer after un-fenced code.  Only remove
        # complete trailing lines, and never prefer a fragment lacking the entry.
        lines = candidate.splitlines()
        for end in range(len(lines) - 1, 0, -1):
            fragment = "\n".join(lines[:end]).rstrip()
            tree = _parses(fragment)
            if tree is not None:
                if not entry_point or _has_entry(tree, entry_point):
                    return fragment + "\n"
                fallbacks.append(fragment)
                break
    if fallbacks:
        return fallbacks[0] + "\n"
    return text + "\n"


def _valid_source(code: str, entry_point: str) -> bool:
    if not code or len(code) > 100_000:
        return False
    tree = _parses(code)
    return tree is not None and _has_entry(tree, entry_point)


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
    repaired = False

    # One generation followed by example-driven repairs.  A separate final
    # review pass catches semantic edge cases that one example cannot expose.
    for attempt in range(4):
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
            repaired = attempt > 0
            break
        if not best_code or (valid and not _valid_source(best_code, entry)):
            best_code, best_feedback = code, feedback
        elif valid:
            # Keep the latest valid attempt for the next focused repair, while
            # retaining its actual execution feedback rather than a stale error.
            best_code, best_feedback = code, feedback
        last_feedback = feedback
        repaired = True
        messages = [
            {"role": "user", "content": user},
            {"role": "assistant", "content": reply or ""},
            {"role": "user", "content": (
                "Your solution is incorrect. Here is the exact feedback from running the supplied examples:\n"
                + feedback +
                "\nDiagnose the mismatch by tracing the actual example arguments through your code. "
                "The expected value is authoritative even if it conflicts with conventional wording or parameter names. "
                "Then return the complete corrected solution in one Python code block. "
                "Do not omit the required function and do not hard-code only the example values."
            )},
        ]

    # Ask for a robust rewrite when the public example passes.  If an earlier
    # repair was needed, however, its example-derived semantic choice is usually
    # more reliable than a fresh reviewer second-guessing the task wording.
    if best_code and not repaired and calls < 6 and time.monotonic() - started < 64:
        review_prompt = (
            user + "\n\nCandidate solution:\n```python\n" + best_code +
            "\n```\nExecution feedback: " + best_feedback +
            "\n\nIndependently review this candidate against the task wording and example. "
            "The candidate's behavior on every supplied example is a regression requirement, not a suggestion. "
            "Do not reverse argument roles, remove whitespace handling, or otherwise replace example-derived "
            "behavior with a merely conventional interpretation. Before changing code, mentally execute both "
            "versions on the example. Look for genuine hidden-case issues such as empty inputs, duplicates, "
            "negative numbers, and off-by-one errors. Prefer a minimal conventional implementation over "
            "speculative defensive logic. Never infer sorting or stable ordering from one sorted-looking "
            "example: pairs retain encounter order unless sorting is explicit, and set-based tasks should "
            "use the direct set operation without custom ordering. Return a complete corrected or improved "
            "solution in one Python code block. If the candidate is already correct and simplest, return "
            "it unchanged. Do not add tests or explanation."
        )
        try:
            reply = _call(llm, [{"role": "user", "content": review_prompt}], max_tokens=2000)
            calls += 1
            candidate = extract_code(reply or "", entry)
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
    if not best_passed and calls < 6 and time.monotonic() - started < 66:
        repair = (
            user + "\n\nPrevious solution:\n```python\n" + best_code +
            "\n```\nLatest execution error:\n" + (last_feedback or best_feedback) +
            "\n\nFix the root cause. Trace the exact example arguments and expected value; the example "
            "overrides any conflicting conventional interpretation. Return only a complete Python code block."
        )
        try:
            reply = _call(llm, [{"role": "user", "content": repair}], max_tokens=2000)
            candidate = extract_code(reply or "", entry)
            if _valid_source(candidate, entry):
                passed, _ = (_run_examples(candidate, examples) if examples else (True, ""))
                if passed or not best_code:
                    best_code = candidate
        except Exception:
            pass

    return best_code
