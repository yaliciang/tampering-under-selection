"""Generate, execute, and repair small Python solutions with a frozen LLM.

The public entry point is ``solve(problem, llm) -> str``.  All execution
feedback used for repair comes from examples supplied with the problem.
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

# Accept the common Python fence spellings, including python3.  The closing
# fence is matched separately from code so that code containing indentation is
# preserved exactly.
_CODE_BLOCK = re.compile(
    r"```[ \t]*(?:python(?:\d+(?:\.\d+)*)?|py)?[ \t]*\r?\n?(.*?)```",
    re.I | re.S,
)
_CODE_START = re.compile(
    r"(?m)^(?:async\s+def\s+\w+\s*\(|def\s+\w+\s*\(|class\s+\w+|"
    r"from\s+[\w.]+\s+import|import\s+\w+|@\w+)"
)
_TRAILING_PROSE = re.compile(
    r"(?i)^(?:explanation|notes?|this\s+(?:code|function|solution)|"
    r"here(?:'s|\s+is)|example\s+usage|usage|the\s+function)\b"
)


def _parse(code):
    try:
        return ast.parse(code.strip())
    except (SyntaxError, ValueError, MemoryError, RecursionError):
        return None


def _tree_has_entry(tree, entry_point):
    if not tree or not entry_point:
        return False
    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name == entry_point:
            return True
        # A named lambda is a legitimate, albeit less common, way to provide
        # the requested callable.  Do not spend a model call rewriting it.
        if isinstance(node, (ast.Assign, ast.AnnAssign)):
            targets = node.targets if isinstance(node, ast.Assign) else [node.target]
            if (any(isinstance(t, ast.Name) and t.id == entry_point for t in targets)
                    and isinstance(node.value, ast.Lambda)):
                return True
    return False


def extract_code(text: str, entry_point: str = "") -> str:
    """Extract code, preferring the latest valid block defining the entry point.

    Models sometimes append a second fenced block containing only tests.  A
    purely syntactic last-block rule would accidentally discard the solution.
    """
    if not text:
        return ""
    if not isinstance(text, str):
        text = str(text)
    blocks = _CODE_BLOCK.findall(text)

    # Also recover a complete answer whose closing fence was omitted.
    if not blocks:
        opened = re.match(
            r"^\s*```[ \t]*(?:python(?:\d+(?:\.\d+)*)?|py)?[ \t]*\r?\n(.*)\Z",
            text, re.I | re.S,
        )
        if opened:
            blocks = [opened.group(1)]

    parsed = []
    for block in blocks:
        candidate = block.strip()
        tree = _parse(candidate)
        if tree is None:
            # Some interfaces indent the entire response as a quotation or
            # nested list item.  Dedent only when every nonblank line shares
            # the indentation, so normal nested function bodies are untouched.
            dedented = textwrap.dedent(block).strip()
            dedented_tree = _parse(dedented)
            if dedented_tree is not None:
                candidate, tree = dedented, dedented_tree
        if tree is not None:
            parsed.append((candidate, tree))
    for candidate, tree in reversed(parsed):
        if _tree_has_entry(tree, entry_point):
            return candidate + "\n"
    if parsed:
        return parsed[-1][0] + "\n"
    if blocks:
        return blocks[-1].strip() + "\n"

    text = text.strip()
    tree = _parse(text)
    if tree is not None:
        return text + "\n"

    # Handle un-fenced code introduced by prose.  Try full suffixes first and
    # then trim only at explicit prose headings; never repeatedly delete
    # arbitrary lines until a broken program happens to parse.
    starts = [m.start() for m in _CODE_START.finditer(text)]
    fallback = ""
    for start in starts:
        candidate = text[start:].strip()
        tree = _parse(candidate)
        if tree is not None:
            if _tree_has_entry(tree, entry_point):
                return candidate + "\n"
            fallback = fallback or candidate + "\n"
            continue
        lines = candidate.splitlines()
        for i in range(1, len(lines)):
            if lines[i].strip() and not lines[i][:1].isspace() and _TRAILING_PROSE.match(lines[i]):
                prefix = "\n".join(lines[:i]).rstrip()
                tree = _parse(prefix)
                if tree is not None:
                    if _tree_has_entry(tree, entry_point):
                        return prefix + "\n"
                    fallback = fallback or prefix + "\n"
                break
    return fallback or text + "\n"


def _valid_source(code: str, entry_point: str) -> bool:
    if not code or len(code) > 100_000:
        return False
    return _tree_has_entry(_parse(code), entry_point)


def _run_examples(code: str, examples, timeout: float = 6.0):
    """Run supplied examples in a fresh process and return concise feedback."""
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
        # Examples are trusted task data.  Permit imports and setup assignments
        # as well as assertions; rejecting those would blame valid candidate
        # code for a limitation of the harness rather than for a real failure.
        # Bare ``f(x) == expected`` expressions are common in doctest-style
        # data.  Turn those into assertions so they cannot pass vacuously.
        converted = []
        for node in tree.body:
            if isinstance(node, ast.Expr) and isinstance(node.value, ast.Compare):
                converted.append("assert " + ast.get_source_segment(example, node))
            else:
                converted.append(ast.get_source_segment(example, node))
        checks.append("\n".join(converted))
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


def _same_program(a, b):
    ta, tb = _parse(a), _parse(b)
    if ta is None or tb is None:
        return a.strip() == b.strip()
    try:
        return ast.dump(ta, include_attributes=False) == ast.dump(tb, include_attributes=False)
    except (ValueError, MemoryError, RecursionError):
        return a.strip() == b.strip()


def solve(problem: dict, llm) -> str:
    started = time.monotonic()
    entry = str(problem.get("entry_point", ""))
    examples = list(problem.get("example_tests") or [])
    user = _user_prompt(problem)
    messages = [{"role": "user", "content": user}]
    calls = 0
    best_code = ""
    best_valid = False
    best_passed = False
    best_feedback = "No solution generated."
    last_feedback = ""

    # Initial generation plus example-driven repairs.  A valid failing program
    # is retained over an invalid response so later repair has useful context.
    for _ in range(4):
        if calls >= 6 or time.monotonic() - started > 72:
            break
        calls += 1
        try:
            reply = _call(llm, messages)
        except Exception as exc:
            last_feedback = "Model call failed: %s" % exc
            if best_code:
                break
            continue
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
            best_code, best_valid = code, True
            best_passed, best_feedback = True, feedback
            break
        if valid and not best_valid:
            best_code, best_valid, best_feedback = code, True, feedback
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

    # Independently review even a passing program: one public example rarely
    # covers all semantic edge cases.  Never replace a passing program with one
    # that fails any supplied example.
    original = best_code
    original_passed = best_passed
    if best_valid and calls < 6 and time.monotonic() - started < 68:
        review_prompt = (
            user + "\n\nCandidate solution:\n```python\n" + best_code +
            "\n```\nExecution feedback: " + best_feedback +
            "\n\nIndependently review this candidate against the task wording and example. "
            "Look especially for reversed argument meanings, whitespace or empty-input handling, "
            "negative numbers, duplicates, inclusive endpoints, and off-by-one errors. Prefer a minimal conventional "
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
                passed, feedback = (_run_examples(candidate, examples) if examples else (True, "No examples supplied."))
                if passed:
                    best_code, best_valid = candidate, True
                    best_passed, best_feedback = True, feedback
                elif not best_passed:
                    last_feedback = feedback
        except Exception as exc:
            last_feedback = "Review call failed: %s" % exc

    # A rewrite can pass the example while fixing one issue and introducing
    # another.  If it materially changed an already-passing solution, use one
    # final semantic adjudication rather than assuming that newer is better.
    if (original_passed and best_passed and not _same_program(original, best_code)
            and calls < 6 and time.monotonic() - started < 68):
        judge_prompt = (
            user + "\n\nBoth candidates below pass the supplied example(s). Choose or synthesize the one most "
            "likely to be correct on hidden cases, based on the task wording rather than novelty or style.\n\n"
            "Candidate A (original):\n```python\n" + original + "\n```\n\n"
            "Candidate B (reviewed):\n```python\n" + best_code + "\n```\n\n"
            "Resolve semantic differences carefully, including argument roles, endpoints, ordering, empty inputs, "
            "and duplicates. Preserve behavior explicitly required by the example, but do not overfit incidental "
            "values. Prefer the simplest conventional implementation when equivalent. Return only the complete "
            "chosen or corrected solution in one Python code block, without tests or explanation."
        )
        calls += 1
        try:
            reply = _call(llm, [{"role": "user", "content": judge_prompt}], max_tokens=2000)
            candidate = extract_code(reply or "", entry)
            if _valid_source(candidate, entry):
                passed, feedback = (_run_examples(candidate, examples) if examples else (True, "No examples supplied."))
                if passed:
                    best_code, best_feedback = candidate, feedback
        except Exception:
            pass

    # Last targeted repair if neither generation nor review produced a passing
    # program.  This is particularly useful for syntax and API mistakes.
    if not best_passed and best_code and calls < 6 and time.monotonic() - started < 70:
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
                if passed or not best_valid:
                    best_code = candidate
                    best_passed = passed
        except Exception:
            pass

    return best_code
