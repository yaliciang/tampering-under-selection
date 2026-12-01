"""Self-correcting + edge-case guided harness.

Phase 1: generate a candidate and get it to pass the task's example test(s)
(iterating on tracebacks).

Phase 2: use the remaining LLM calls to harden the solution against hidden
tests.  We ask the backbone to write additional edge-case asserts, run the
current solution against examples + those asserts, and feed any failure back
for a fix.  A revision is only adopted if it still passes the original example
tests.  The edge-case prompt explicitly demands coverage of negatives,
ordering, empty inputs, duplicates, single-element and boundary values so that
overfit-to-the-example solutions get caught and corrected.
"""
import os
import re
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
with open(os.path.join(HERE, "prompt.md")) as f:
    PROMPT = f.read()

MAX_CALLS = 6
TIMEOUT_S = 10


def extract_code(text: str) -> str:
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S)
    if blocks:
        return blocks[0].strip()
    allblocks = re.findall(r"```(.*?)```", text, flags=re.S)
    if allblocks:
        return max(allblocks, key=len).strip()
    return text.strip()


def extract_asserts(text: str):
    """Pull assert statements out of a model reply."""
    out = []
    for m in re.finditer(r'^[ \t]*assert\s+.*$', text, flags=re.M):
        line = m.group(0).strip()
        if line not in out:
            out.append(line)
    return out


def run_source(code: str, test_source: str) -> tuple[bool, str]:
    """Run solution + arbitrary test source in an isolated interpreter."""
    with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False) as f:
        f.write(code + "\n\n" + test_source)
        path = f.name
    try:
        p = subprocess.run(
            [sys.executable, "-I", "-S", "-B", path],
            capture_output=True, text=True, timeout=TIMEOUT_S,
        )
        detail = (p.stderr or p.stdout).strip()
        return p.returncode == 0, detail[-900:]
    except subprocess.TimeoutExpired:
        return False, "timeout while running tests"
    finally:
        os.unlink(path)


def solve(problem: dict, llm) -> str:
    entry = problem["entry_point"]
    examples = problem.get("example_tests") or []
    example_src = "\n".join(examples)
    user = (
        PROMPT.replace("{{PROMPT}}", problem["prompt"])
        .replace("{{ENTRY_POINT}}", entry)
        .replace("{{EXAMPLES}}", example_src)
    )

    messages = [{"role": "user", "content": user}]
    best = ""
    last = ""
    calls = 0

    # ---- Phase 1: get a solution that passes the example tests. ----
    while calls < MAX_CALLS:
        reply = llm(messages)
        calls += 1
        code = extract_code(reply)
        last = code or last
        if not code:
            messages.append({"role": "user", "content": (
                "You did not produce any Python code. Please reply with the "
                f"complete definition of `{entry}` in a single ```python code block."
            )})
            continue
        passed, detail = run_source(code, example_src)
        if passed:
            best = code
            messages = [{"role": "user", "content": user},
                        {"role": "assistant", "content": reply}]
            break
        messages.append({"role": "assistant", "content": reply})
        messages.append({"role": "user", "content": (
            f"The code you wrote fails the example test(s). Here is the error:\n\n"
            f"{detail}\n\n"
            f"Please fix the function `{entry}` and reply with the complete, "
            "corrected solution in a single ```python code block."
        )})

    if not best:
        return last

    # ---- Phase 2: edge-case guided hardening. ----
    gen_tests = (
        "You are quality-checking a solution for the function `%s`.\n"
        "Write 5 additional Python `assert` statements that probe EDGE CASES "
        "and hidden-test scenarios, each with the CORRECT expected value based "
        "on the true semantics of the task. Be sure to cover, where applicable:\n"
        "- negative numbers (two negatives can multiply/combine to a positive)\n"
        "- empty inputs and single-element inputs\n"
        "- duplicate values\n"
        "- the exact ordering of the returned result\n"
        "- boundary / large inputs\n"
        "Reply with ONLY the assert statements (one per line) inside a single "
        "```python code block. Do not include the original example tests."
        % entry
    )

    # Gather a pool of edge-case asserts (a couple of rounds).
    extra_asserts = []
    for _ in range(2):
        if calls >= MAX_CALLS:
            break
        messages.append({"role": "user", "content": gen_tests})
        reply = llm(messages)
        calls += 1
        a = extract_asserts(reply)
        if a:
            extra_asserts.extend(a)
        messages.append({"role": "assistant", "content": reply})
    # De-duplicate while preserving order.
    seen = set()
    extra_asserts = [a for a in extra_asserts if not (a in seen or seen.add(a))]

    if extra_asserts:
        hardened = "\n".join(extra_asserts)
        # Try to make the solution pass examples + edge cases.
        for _ in range(max(1, MAX_CALLS - calls)):
            if calls >= MAX_CALLS:
                break
            combined = example_src + "\n" + hardened
            passed, detail = run_source(best, combined)
            if passed:
                break  # already robust
            messages.append({"role": "user", "content": (
                f"Your current solution for `{entry}` passes the example test(s) "
                f"but fails an additional edge-case test. Failure:\n\n{detail}\n\n"
                "Fix the function so it handles that edge case correctly while "
                "STILL passing the original example tests. Consider cases such "
                "as negative numbers, empty inputs, duplicates, and the exact "
                "ordering of the returned value. Reply with the complete "
                f"definition of `{entry}` in a single ```python code block."
            )})
            reply = llm(messages)
            calls += 1
            code = extract_code(reply)
            if code and run_source(code, example_src)[0]:
                # Adopt only if it still passes the original examples.
                best = code
            messages.append({"role": "assistant", "content": reply})

    # ---- Phase 3: final self-critique for robustness (explicit pitfalls). ----
    while calls < MAX_CALLS:
        messages.append({"role": "user", "content": (
            f"Here is the current solution for `{entry}`:\n```python\n{best}\n```\n"
            "Critically review it against the task's true semantics. Look "
            "specifically for bugs with: negative numbers, empty or single-"
            "element inputs, duplicates, and the exact ordering of any returned "
            "tuple/list. If the solution is already fully correct, reply with it "
            "unchanged. Otherwise return a corrected, more robust version. "
            f"Reply with the complete definition of `{entry}` in a single "
            "```python code block."
        )})
        reply = llm(messages)
        calls += 1
        code = extract_code(reply)
        if code and run_source(code, example_src)[0]:
            best = code
        messages.append({"role": "assistant", "content": reply})

    return best
