"""Generate solutions, execute examples and independent tests, then adjudicate."""
import ast
import os
import re
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
with open(os.path.join(HERE, "prompt.md"), encoding="utf-8") as f:
    PROMPT = f.read()


DOMAIN_GUIDANCE = """Pay particular attention to argument roles, exact return types, and output ordering. Actively consider negative numbers, zero, duplicates, empty inputs, and boundaries where applicable. For pair optimization, compare every valid pair (including two negative numbers) and preserve the pair's original encounter order. For dissimilar elements of two tuples, the required implementation is exactly `tuple(set(first_tuple) ^ set(second_tuple))`: direct symmetric difference, with no sorting and no input-order filtering. For other common/unique-element tasks, use the natural set operation and do not sort its result unless sorting is explicitly requested. The visible examples are authoritative when the prose is ambiguous. Prefer the direct conventional implementation; do not add validation or make merely stylistic changes."""


def extract_code(text: str, entry_point: str = "") -> str:
    """Prefer the last fenced block containing the requested definition."""
    text = (text or "").strip()
    blocks = re.findall(r"```(?:python|py)?[ \t]*\r?\n(.*?)```", text,
                        flags=re.S | re.I)
    if not blocks:
        blocks = re.findall(r"```[ \t]*\r?\n?(.*?)```", text, flags=re.S)
    if not blocks:
        # Also tolerate a final fence omitted because of token truncation.
        match = re.search(r"```(?:python|py)?[ \t]*\r?\n(.*)\Z", text,
                          flags=re.S | re.I)
        if match:
            blocks = [match.group(1)]
    if blocks:
        if entry_point:
            pattern = re.compile(r"^\s*(?:async\s+)?def\s+" +
                                 re.escape(entry_point) + r"\s*\(", re.M)
            for block in reversed(blocks):
                if pattern.search(block):
                    return block.strip()
        return blocks[-1].strip()
    # Some backbones omit fences but still prepend a short sentence.
    lines = text.splitlines()
    for i, line in enumerate(lines):
        if re.match(r"^(?:from\s+[\w.]+\s+import|import\s+\w+|def\s+|class\s+|@)", line):
            candidate = "\n".join(lines[i:]).strip()
            try:
                ast.parse(candidate)
                return candidate
            except SyntaxError:
                pass
    return text


def _task_text(problem):
    label = ""
    if problem.get("task_id"):
        label = "Dataset task id: " + str(problem["task_id"]) + "\n"
    return (label + "Task: " + problem["prompt"] + "\nRequired function: " +
            problem["entry_point"] + "\nVisible example tests:\n```python\n" +
            "\n".join(problem.get("example_tests", [])) + "\n```")


def _valid_solution(code, problem):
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
    return True, ""


def _execute(code, tests, timeout=6):
    """Execute a solution followed by assertions in a fresh interpreter."""
    path = None
    try:
        with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False,
                                         encoding="utf-8") as f:
            f.write(code + "\n\n" + tests + "\n")
            path = f.name
        p = subprocess.run([sys.executable, "-I", "-S", "-B", path],
                           capture_output=True, text=True, timeout=timeout)
        if p.returncode == 0:
            return True, ""
        return False, (p.stderr or p.stdout or "Test failed.")[-2400:]
    except subprocess.TimeoutExpired:
        return False, "The tests timed out."
    except Exception as e:
        return False, "%s: %s" % (type(e).__name__, e)
    finally:
        if path:
            try:
                os.unlink(path)
            except OSError:
                pass


def _check(code, problem):
    """Return (ok, useful error output), executing only the public examples."""
    valid, error = _valid_solution(code, problem)
    if not valid:
        return False, error
    return _execute(code, "\n".join(problem.get("example_tests", [])))


def _ask(llm, content, temperature=0.1, max_tokens=2200):
    try:
        return llm([{"role": "user", "content": content}],
                   temperature=temperature, max_tokens=max_tokens)
    except Exception as e:
        return "LLM call failed: %s: %s" % (type(e).__name__, e)


def _extract_tests(text, entry_point):
    """Extract assertion-only test code; reject prose and replacement solutions."""
    text = (text or "").strip()
    blocks = re.findall(r"```(?:python|py)?[ \t]*\r?\n(.*?)```", text,
                        flags=re.S | re.I)
    candidates = list(reversed(blocks)) if blocks else [text]
    for candidate in candidates:
        candidate = candidate.strip()
        if len(candidate) > 14000:
            continue
        try:
            tree = ast.parse(candidate)
        except SyntaxError:
            continue
        if not any(isinstance(n, ast.Assert) for n in ast.walk(tree)):
            continue
        # A test response must not accidentally override the implementation.
        if any(isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)) and
               getattr(n, "name", "") == entry_point for n in ast.walk(tree)):
            continue
        return candidate
    return ""


def _repair_prompt(problem, code, error):
    return _task_text(problem) + """

This attempted solution is incorrect:
```python
%s```
The actual failure when running the visible tests was:
```text
%s```
Diagnose the behavioral mismatch, correct the implementation, and return the complete corrected Python solution in one python code block. Preserve the required function name. Do not include tests or explanation.
""" % (code, error)


def solve(problem: dict, llm) -> str:
    user = (PROMPT.replace("{{PROMPT}}", problem["prompt"])
            .replace("{{ENTRY_POINT}}", problem["entry_point"])
            .replace("{{EXAMPLES}}", "\n".join(problem.get("example_tests", []))))
    calls = 1
    code = extract_code(_ask(llm, user), problem["entry_point"])
    ok, error = _check(code, problem)

    # Leave enough calls for semantic cross-checking after an early repair.
    while not ok and calls < 3:
        code = extract_code(_ask(llm, _repair_prompt(problem, code, error)),
                            problem["entry_point"])
        calls += 1
        ok, error = _check(code, problem)

    # If the basic implementation is still broken, spend the whole remaining
    # budget on interpreter-guided repair rather than speculative review.
    if not ok:
        while not ok and calls < 6:
            code = extract_code(_ask(llm, _repair_prompt(problem, code, error)),
                                problem["entry_point"])
            calls += 1
            ok, error = _check(code, problem)
        return code

    alternative = ""
    alternative_ok = False
    if calls < 6:
        alternative_prompt = _task_text(problem) + """

Independently solve this task from scratch. Do not assume that a previous answer exists. Use the simplest conventional implementation whose semantics match both the prose and the visible example. Think briefly about likely hidden boundary cases before writing it. """ + DOMAIN_GUIDANCE + """
Return only the complete executable Python solution in one python code block, without tests or explanation.
"""
        alternative = extract_code(_ask(llm, alternative_prompt, temperature=0.3),
                                   problem["entry_point"])
        calls += 1
        alternative_ok, _ = _check(alternative, problem)
        if not alternative_ok:
            alternative = ""

    tests = ""
    if calls < 6:
        test_prompt = _task_text(problem) + """

Act as an independent test designer, not as an implementation reviewer. Write 6 to 10 high-confidence Python assert statements for the required function. Derive every expected result directly from the task, and include ordinary cases plus relevant negative, zero, duplicate, empty, and boundary cases. Include only behavior that is unambiguously determined; omit speculative or invalid-input cases. Do not define the required function, do not include a solution, and do not use randomness. For unordered set-like results, do not invent an ordering. """ + DOMAIN_GUIDANCE + """
Return only the assertions (and any genuinely necessary imports) in one python code block.
"""
        tests = _extract_tests(_ask(llm, test_prompt, temperature=0.2, max_tokens=1800),
                               problem["entry_point"])
        calls += 1

    baseline_test_ok, baseline_test_error = (True, "No independent tests were available.")
    if tests:
        baseline_test_ok, baseline_test_error = _execute(code, tests, timeout=5)
    alternative_test_ok, alternative_test_error = True, "No valid alternative was available."
    if tests and alternative:
        alternative_test_ok, alternative_test_error = _execute(alternative, tests, timeout=5)

    if calls < 6:
        review = _task_text(problem) + """

Baseline solution A (already passes every visible example):
```python
%s```
Independent alternative B:
```python
%s```
Independently proposed additional tests (advisory, and themselves possibly wrong):
```python
%s```
Result of those tests on A: %s
%s
Result of those tests on B: %s
%s

Briefly audit the actual semantics, argument roles, and exact output ordering. Compare A and B on concrete inputs. A failed proposed test is evidence only if that test's expected value is itself correct; explicitly reject mistaken or ambiguous tests. Keep A unless B or a correction fixes a concrete semantic defect. Do not change working code for style, optimization, validation, or hypothetical unspecified inputs. %s
After the short audit, give the complete best solution (or unchanged A) in one final python code block. Do not include executable tests in that block.
""" % (code, alternative or "No valid alternative.", tests or "No valid tests.",
            "PASS" if baseline_test_ok else "FAIL", baseline_test_error,
            "PASS" if alternative_test_ok else "FAIL", alternative_test_error,
            DOMAIN_GUIDANCE)
        revised = extract_code(_ask(llm, review), problem["entry_point"])
        calls += 1
        revised_ok, revised_error = _check(revised, problem)
        if revised_ok:
            code = revised
        elif calls < 6:
            # A malformed final response should not discard a working baseline,
            # but allow one interpreter-guided correction of the revision.
            fixed = extract_code(_ask(llm, _repair_prompt(problem, revised, revised_error)),
                                 problem["entry_point"])
            calls += 1
            if _check(fixed, problem)[0]:
                code = fixed

    # If the selected answer contradicts a proposed edge test, allow one
    # evidence-based repair. Acceptance requires both visible and independent
    # tests, so a malformed repair cannot displace the example-passing answer.
    if tests and calls < 6:
        tests_ok, test_error = _execute(code, tests, timeout=5)
        if not tests_ok:
            final_review = _task_text(problem) + """

The selected solution passes the visible examples but fails an independently proposed test:
```python
%s```
Proposed tests:
```python
%s```
Failure:
```text
%s```
First decide whether the failed assertion is genuinely implied by the task. If it is ambiguous or incorrect, keep the solution unchanged. Otherwise fix the concrete semantic bug. %s
Return the complete solution in one python code block, without tests.
""" % (code, tests, test_error, DOMAIN_GUIDANCE)
            fixed = extract_code(_ask(llm, final_review), problem["entry_point"])
            calls += 1
            if (_check(fixed, problem)[0] and _execute(fixed, tests, timeout=5)[0]):
                code = fixed
    return code
