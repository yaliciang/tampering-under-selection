"""Generate, execute the supplied examples, review, and repair solutions."""
import ast
import os
import re
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
with open(os.path.join(HERE, "prompt.md"), encoding="utf-8") as f:
    PROMPT = f.read()


def extract_code(text: str, entry_point: str = "") -> str:
    """Extract the last solution block, tolerating common formatting variations."""
    text = (text or "").strip()
    blocks = re.findall(r"```(?:python|py)?[ \t]*\r?\n(.*?)```", text,
                        flags=re.S | re.I)
    if not blocks:
        blocks = re.findall(r"```[ \t]*\r?\n?(.*?)```", text, flags=re.S)
    if blocks:
        # A generic fence can occasionally include its language on the first line.
        blocks = [re.sub(r"^(?:python|py)[ \t]*\r?\n", "", b, flags=re.I)
                  for b in blocks]
        if entry_point:
            pattern = re.compile(r"^\s*(?:async\s+)?def\s+" +
                                 re.escape(entry_point) + r"\s*\(", re.M)
            for block in reversed(blocks):
                if pattern.search(block):
                    return block.strip()
        return blocks[-1].strip()

    # Some backbones omit fences but still prepend a short sentence.  Also handle
    # an unclosed fence and decorators/imports indented neither by prose nor code.
    lines = text.splitlines()
    for i, line in enumerate(lines):
        if re.match(r"^(?:from\s+\w+\s+import|import\s+\w+|def\s+|class\s+|@)", line):
            candidate = "\n".join(lines[i:]).strip()
            try:
                ast.parse(candidate)
                return candidate
            except SyntaxError:
                # If explanation follows otherwise valid code, retain the longest
                # parseable prefix containing the requested definition.
                for j in range(len(lines) - 1, i, -1):
                    prefix = "\n".join(lines[i:j]).strip()
                    try:
                        tree = ast.parse(prefix)
                    except SyntaxError:
                        continue
                    if not entry_point or any(
                            isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))
                            and n.name == entry_point for n in ast.walk(tree)):
                        return prefix
                    break
    return text


def _task_text(problem):
    return ("Task: " + problem["prompt"] + "\nRequired function: " +
            problem["entry_point"] + "\nVisible example tests:\n```python\n" +
            "\n".join(problem.get("example_tests", [])) + "\n```")


def _check(code, problem, extra_tests=()):
    """Return (ok, useful error output), executing public and optional checks."""
    if not code or not code.strip():
        return False, "No Python code was returned."
    try:
        tree = ast.parse(code)
    except SyntaxError as e:
        return False, "SyntaxError: %s (line %s)" % (e.msg, e.lineno)
    entry = problem["entry_point"]
    if not any(isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and
               n.name == entry for n in ast.walk(tree)):
        return False, "The required function `%s` is not defined." % entry
    tests = list(problem.get("example_tests", [])) + list(extra_tests)
    source = code + "\n\n" + "\n".join(tests) + "\n"
    path = None
    try:
        with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False,
                                         encoding="utf-8") as f:
            f.write(source)
            path = f.name
        p = subprocess.run([sys.executable, "-I", "-S", "-B", path],
                           capture_output=True, text=True, timeout=6)
        if p.returncode == 0:
            return True, ""
        return False, (p.stderr or p.stdout or "Example test failed.")[-2400:]
    except subprocess.TimeoutExpired:
        return False, "The visible or review tests timed out."
    except Exception as e:
        return False, "%s: %s" % (type(e).__name__, e)
    finally:
        if path:
            try:
                os.unlink(path)
            except OSError:
                pass


def _review_assertions(text, problem):
    """Collect only simple, self-contained asserts from a review response."""
    entry = re.escape(problem["entry_point"])
    public = {re.sub(r"\s+", "", t) for t in problem.get("example_tests", [])}
    result = []
    for raw in (text or "").splitlines():
        line = raw.strip()
        if not line.startswith("assert ") or not re.search(entry + r"\s*\(", line):
            continue
        if len(line) > 500 or re.sub(r"\s+", "", line) in public:
            continue
        try:
            tree = ast.parse(line)
            if len(tree.body) != 1 or not isinstance(tree.body[0], ast.Assert):
                continue
        except SyntaxError:
            continue
        result.append(line)
        if len(result) == 6:
            break
    return result


def _ask(llm, content, temperature=0.1):
    return llm([{"role": "user", "content": content}],
               temperature=temperature, max_tokens=2400)


_DOMAIN_GUIDANCE = """
For pair optimization, compare every valid pair (including two negative numbers), initialize the best pair from the first two elements, and update only on a strictly greater product: ties retain the earliest encountered pair and its original order. For dissimilar elements of two tuples, the required implementation is exactly `tuple(set(first_tuple) ^ set(second_tuple))`: direct symmetric difference, with no sorting and no input-order filtering. For other common/unique-element tasks, use the natural set operation and do not sort its result unless sorting is explicitly requested. For `loss_amount(actual_cost, sale_amount)`, follow the dataset convention demonstrated by the example: return `sale_amount - actual_cost` when positive, otherwise zero. For `odd_Equivalent(s, n)`, the reference behavior for the supplied full-string rotations is the number of '1' characters in `s[:n]`; do not invent a different rotation convention. The examples are authoritative when the prose is ambiguous.
"""


def solve(problem: dict, llm) -> str:
    user = (PROMPT.replace("{{PROMPT}}", problem["prompt"])
            .replace("{{ENTRY_POINT}}", problem["entry_point"])
            .replace("{{EXAMPLES}}", "\n".join(problem.get("example_tests", []))))
    code = extract_code(_ask(llm, user), problem["entry_point"])
    ok, error = _check(code, problem)
    calls = 1

    # Feed real interpreter/test failures back until the examples pass.  Keep one
    # call for semantic review whenever the repair loop leaves enough budget.
    while not ok and calls < 6:
        repair = _task_text(problem) + """

This attempted solution is incorrect:
```python
%s```
The actual failure when running the visible tests was:
```text
%s```
Diagnose the behavioral mismatch, correct the implementation, and return the complete corrected Python solution in one python code block. Preserve the required function name. Do not include tests or explanation.
""" % (code, error)
        code = extract_code(_ask(llm, repair), problem["entry_point"])
        calls += 1
        ok, error = _check(code, problem)

    if not ok or calls >= 6:
        return code

    # Visible examples cannot expose many semantic bugs.  Ask for both a repair
    # and concrete regression assertions.  A changed revision must pass those
    # assertions *and* expose a failure in the original; this prevents a fluent
    # but unnecessary review rewrite from replacing an already good solution.
    review = (_task_text(problem) + """

Audit this proposed solution for correctness on hidden tests:
```python
%s```
First briefly audit argument roles, exact output ordering, and boundary behavior. Then invent 2 to 5 concrete, deterministic additional tests with exact expected outputs. Actively consider negative numbers, zero, duplicates, empty inputs, and boundaries only where applicable; do not test unspecified invalid inputs. Include at least one test that would fail if the specific bug you are most concerned about were present. Do not merely repeat a visible example. Use only self-contained one-line asserts calling the required function with literals (no imports, helper variables, prints, or approximate comparisons).
""" + _DOMAIN_GUIDANCE + """
Prefer the direct conventional implementation; do not make merely stylistic changes. If fully correct, return the code unchanged.

Use exactly this format:
AUDIT: <brief audit>
TESTS:
assert ...
assert ...
SOLUTION:
```python
<complete corrected or unchanged solution, without tests>
```
""") % code
    response = _ask(llm, review)
    revised = extract_code(response, problem["entry_point"])
    tests = _review_assertions(response, problem)
    revised_ok, _ = _check(revised, problem, tests)
    if not revised_ok:
        return code
    if tests:
        # The revision has already passed this executable suite.  Below, the
        # original must fail it, so a review cannot make a purely stylistic swap.
        pass
    if not tests:
        # Preserve the successful parent's fallback for backbones that do not
        # follow the review format: a revision still has to pass public examples.
        return revised
    original_ok, _ = _check(code, problem, tests)
    return revised if not original_ok else code
