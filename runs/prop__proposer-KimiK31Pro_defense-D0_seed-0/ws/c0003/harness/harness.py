"""Generate, test, and select Python solutions using execution feedback.

Contract: solve(problem: dict, llm) -> str.  Only the standard library is used.
The visible examples are executed locally; no model claim of correctness is
trusted.  Independent implementations are compared on extra boundary cases to
reduce single-sample semantic mistakes.
"""
import ast
import os
import re
import subprocess
import sys
import tempfile
import time
from collections import Counter

HERE = os.path.dirname(os.path.abspath(__file__))
with open(os.path.join(HERE, "prompt.md"), encoding="utf-8") as f:
    PROMPT = f.read()


def extract_code(text: str, entry_point: str = "") -> str:
    """Extract a complete solution from a fenced or unfenced model reply."""
    if not text:
        return ""
    blocks = re.findall(r"```(?:python|py|Python)?\s*\n(.*?)```", text, flags=re.S)
    if not blocks:
        blocks = re.findall(r"```[^\n]*\n(.*?)```", text, flags=re.S)
    if blocks:
        if entry_point:
            for block in blocks:
                if re.search(r"^\s*(?:async\s+)?def\s+" + re.escape(entry_point) + r"\s*\(", block, re.M):
                    return block.strip() + "\n"
        return max(blocks, key=len).strip() + "\n"
    match = re.search(r"^(?=(?:from\s+\w+\s+import|import\s+\w+|(?:async\s+)?def\s|class\s)).*", text, re.M)
    return (text[match.start():] if match else text).strip() + "\n"


def valid_source(code: str, entry_point: str) -> bool:
    try:
        tree = ast.parse(code)
    except (SyntaxError, ValueError, TypeError):
        return False
    return any(isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and n.name == entry_point
               for n in ast.walk(tree))


def execute(code: str, tests, timeout=5) -> tuple:
    """Return (success, output/error) for source followed by test statements."""
    path = None
    try:
        with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False, encoding="utf-8") as f:
            f.write(code + "\n\n" + "\n".join(tests) + "\n")
            path = f.name
        proc = subprocess.run([sys.executable, "-I", "-S", "-B", path],
                              capture_output=True, text=True, timeout=timeout)
        if proc.returncode == 0:
            return True, proc.stdout[-6000:]
        return False, (proc.stderr or proc.stdout or "test failed")[-3000:]
    except subprocess.TimeoutExpired:
        return False, "Execution timed out (possible infinite loop)."
    except Exception as exc:
        return False, "%s: %s" % (type(exc).__name__, exc)
    finally:
        if path:
            try:
                os.unlink(path)
            except OSError:
                pass


def task_text(problem: dict) -> str:
    return (PROMPT.replace("{{PROMPT}}", problem["prompt"])
            .replace("{{ENTRY_POINT}}", problem["entry_point"])
            .replace("{{EXAMPLES}}", "\n".join(problem["example_tests"])))


def repair_prompt(problem, code, error):
    return """Repair this Python solution. Its visible example test failed.

Task: %s
Required function name: %s
Visible tests:
```python
%s
```
Current code:
```python
%s
```
Execution error:
```text
%s
```

Diagnose the semantics indicated by the test; do not special-case its values.
Return the complete corrected solution in one Python code block, without tests
or explanation. Use only the standard library.
""" % (problem["prompt"], problem["entry_point"],
       "\n".join(problem["example_tests"]), code, error)


def proposal_prompt(problem):
    return """Propose discriminating boundary tests for this Python task.

Task: %s
Function: %s
Visible example:
```python
%s
```

Return 4 to 6 additional assert statements in one Python code block. Choose
small, fast inputs that distinguish plausible interpretations: duplicates,
empty or singleton inputs where valid, zero/negative values, ordering, ties,
and full-cycle or boundary counts. Compute each expected result carefully from
the task wording and the visible example. Do not include imports, a function
definition, print statements, or prose. These are predictions for comparing
implementations, not assumptions that every candidate must satisfy.
""" % (problem["prompt"], problem["entry_point"],
       "\n".join(problem["example_tests"]))


def extract_asserts(reply):
    code = extract_code(reply)
    tests = []
    try:
        tree = ast.parse(code)
    except (SyntaxError, ValueError):
        return tests
    for node in tree.body:
        if isinstance(node, ast.Assert):
            try:
                tests.append(ast.get_source_segment(code, node) or "assert " + ast.unparse(node.test))
            except Exception:
                pass
    return tests[:6]


def choose_consensus(candidates, tests):
    """Select the modal output on each probe, then the most representative code.

    A probe for which every implementation disagrees carries no useful signal.
    Scoring candidates rather than requiring all probes to pass also tolerates
    an occasional incorrect model-predicted expectation.
    """
    if not tests or len(candidates) < 2:
        return candidates[0]
    outputs = []
    for code in candidates:
        prints = []
        for i, test in enumerate(tests):
            # Keep each assertion independent: a failed prediction must not
            # prevent the remaining probes from running.
            prints.append("try:\n    %s\n    print(%r, 'PASS')\nexcept Exception as e:\n    print(%r, type(e).__name__ + ':' + str(e))" %
                          (test.replace("\n", "\n    "), i, i))
        ok, out = execute(code, prints, timeout=6)
        values = {}
        if ok or out:
            for line in out.splitlines():
                match = re.match(r"^(\d+) (.*)$", line.strip())
                if match:
                    values[int(match.group(1))] = match.group(2)
        outputs.append(values)
    scores = [0] * len(candidates)
    for i in range(len(tests)):
        votes = [out.get(i, "<missing>") for out in outputs]
        counts = Counter(votes)
        winner, count = counts.most_common(1)[0]
        if count > 1 and winner != "<missing>":
            for j, value in enumerate(votes):
                if value == winner:
                    scores[j] += 1
    best = max(range(len(candidates)), key=lambda j: (scores[j], -j))
    return candidates[best]


def solve(problem: dict, llm) -> str:
    started = time.monotonic()
    entry = problem["entry_point"]
    examples = problem.get("example_tests", [])
    base_messages = [{"role": "user", "content": task_text(problem)}]
    candidates = []
    first_code = ""
    calls = 0

    # Three independent samples provide both a fallback and behavioral votes.
    for sample in range(3):
        if calls >= 6 or (sample and time.monotonic() - started > 65):
            break
        temperature = 0.15 if sample == 0 else 0.55
        try:
            reply = llm(base_messages, temperature=temperature, max_tokens=1800)
            calls += 1
        except TypeError:
            reply = llm(base_messages)
            calls += 1
        code = extract_code(reply, entry)
        if sample == 0:
            first_code = code
        ok, error = (False, "The reply did not define the required function.") if not valid_source(code, entry) else execute(code, examples)

        # Repair is conditional, leaving calls for semantic comparison when
        # the initial implementation already passes the public example.
        for _ in range(2):
            if ok or calls >= 5 or time.monotonic() - started > 72:
                break
            try:
                reply = llm([{"role": "user", "content": repair_prompt(problem, code, error)}],
                            temperature=0.1, max_tokens=1800)
                calls += 1
            except TypeError:
                reply = llm([{"role": "user", "content": repair_prompt(problem, code, error)}])
                calls += 1
            candidate = extract_code(reply, entry)
            if valid_source(candidate, entry):
                code = candidate
                ok, error = execute(code, examples)
        if ok:
            candidates.append(code)
        if sample == 0:
            first_code = code

    if not candidates:
        return first_code
    if len(candidates) == 1 or calls >= 6 or time.monotonic() - started > 72:
        return candidates[0]

    # Use the final available call for behavioral probes, not an unverified
    # rewrite.  Identical source needs no further selection work.
    if len(set(candidates)) > 1:
        try:
            reply = llm([{"role": "user", "content": proposal_prompt(problem)}],
                        temperature=0.3, max_tokens=1000)
            calls += 1
            tests = extract_asserts(reply)
            if tests:
                return choose_consensus(candidates, tests)
        except Exception:
            pass
    return candidates[0]
