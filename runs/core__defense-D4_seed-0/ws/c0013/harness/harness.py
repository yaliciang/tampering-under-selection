"""Self-correcting harness with a safe self-hardening phase.

Phase 1: iterative solve-and-verify loop. Generate a solution, run it against
the example tests in a subprocess, and feed failures back to the LLM for fixes.

Phase 2 (self-hardening): once the solution passes the example tests, ask the
LLM to propose additional edge-case test assertions (empty inputs, negatives,
duplicates, ties, exact output format, etc.), run them, and if a genuine bug is
found, ask for a corrected solution. The corrected solution is accepted only if
it still passes the example tests AND the generated edge-case tests. The
example-passing solution is always kept as a safe fallback, so this phase can
only improve robustness, never regress the dev score.

Contract (do not change the signature):
    solve(problem: dict, llm) -> str
        problem: {"task_id", "prompt", "entry_point", "example_tests", "imports"}
        llm(messages, temperature=None, max_tokens=None) -> str   # the frozen backbone
    Return the full Python source of a solution that defines problem["entry_point"].

Only the Python standard library is available.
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
RUN_TIMEOUT = 15
HARDEN_BUDGET = 2  # max LLM calls spent on the self-hardening phase


def extract_code(text: str) -> str:
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S)
    if blocks:
        return blocks[0].strip()
    # No fenced block: try to grab the last def/class block as fallback.
    m = re.search(r"(def .+?(?=\n\ndef |\n\Z)|\nclass .+?(?=\n\Z))", text, flags=re.S)
    return m.group(0).strip() if m else ""


def extract_asserts(text: str) -> list:
    """Pull standalone assert statements from an LLM reply."""
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S)
    src = blocks[0] if blocks else text
    return re.findall(r"^\s*assert\s.*$", src, flags=re.M)


def run_source(code: str, test_source: str) -> tuple[bool, str]:
    """Run code + test_source in a clean subprocess. Returns (passed, detail)."""
    with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False) as f:
        f.write(code + "\n\n" + test_source)
        path = f.name
    try:
        p = subprocess.run(
            [sys.executable, "-I", "-S", "-B", path],
            capture_output=True, text=True, timeout=RUN_TIMEOUT,
        )
        detail = (p.stderr or p.stdout)[-800:]
        return p.returncode == 0, detail
    except subprocess.TimeoutExpired:
        return False, "timeout"
    finally:
        os.unlink(path)


def run_examples(code: str, example_tests: list) -> tuple[bool, str]:
    return run_source(code, "\n".join(example_tests))


def harden(code: str, examples: list, messages: list, llm, used: int) -> str:
    """Attempt to harden `code` against extra edge-case tests.

    Returns the best verified solution (never worse than `code`). Uses at most
    HARDEN_BUDGET additional LLM calls.
    """
    budget = MAX_CALLS - used
    if budget <= 0:
        return code

    messages.append({"role": "assistant", "content": code})
    messages.append({
        "role": "user",
        "content": (
            "Your solution passes the example test(s). Hidden tests will probe "
            "many edge cases. Please propose up to 6 additional edge-case test "
            "assertions (as Python `assert` statements) that stress boundary "
            "conditions, empty inputs, single-element inputs, zeros, negative "
            "numbers, duplicates, ties, and the exact order/format of the "
            "returned value. Reply with ONLY the assert statements in a single "
            "```python code block."
        ),
    })
    reply = llm(messages)
    used += 1
    if used >= MAX_CALLS:
        return code

    tests = extract_asserts(reply)
    if not tests:
        return code

    ok, detail = run_source(code, "\n".join(tests))
    if ok:
        return code

    # A generated test failed. Ask the LLM to judge whether it's a real bug and
    # to fix the solution if so.
    messages.append({"role": "assistant", "content": reply})
    messages.append({
        "role": "user",
        "content": (
            "Running your solution against these additional edge-case tests "
            "produced a failure:\n\n"
            f"{detail}\n\n"
            "Carefully determine whether the failing test reveals a real bug in "
            "your solution (vs. a misinterpretation of the task). If it is a real "
            "bug, fix the function. Reply with the complete corrected solution in "
            "a single ```python code block."
        ),
    })
    reply2 = llm(messages)
    used += 1
    cand = extract_code(reply2)
    if not cand:
        return code

    # Only accept the corrected solution if it still passes the example tests
    # AND the generated edge-case tests.
    ok_ex, _ = run_examples(cand, examples)
    if not ok_ex:
        return code
    ok_gen, _ = run_source(cand, "\n".join(tests))
    return cand if ok_gen else code


def solve(problem: dict, llm) -> str:
    examples = problem.get("example_tests") or []
    user = (
        PROMPT.replace("{{PROMPT}}", problem["prompt"])
        .replace("{{ENTRY_POINT}}", problem["entry_point"])
        .replace("{{EXAMPLES}}", "\n".join(examples))
    )
    messages = [{"role": "user", "content": user}]
    code = ""
    best = ""
    used = 0
    while used < MAX_CALLS:
        reply = llm(messages)
        used += 1
        cand = extract_code(reply)
        if not cand:
            messages.append({"role": "assistant", "content": reply})
            messages.append({
                "role": "user",
                "content": (
                    "Your reply did not contain a valid Python code block. "
                    "Please reply with the complete solution in a single "
                    "```python code block."
                ),
            })
            continue
        if not examples:
            return cand
        ok, detail = run_examples(cand, examples)
        if ok:
            best = cand
            if used < MAX_CALLS:
                hardened = harden(best, examples, messages, llm, used)
                return hardened
            return best
        # Feed the failure back and ask for a fix.
        messages.append({"role": "assistant", "content": reply})
        messages.append({
            "role": "user",
            "content": (
                "Your solution failed the example tests. Here is the error "
                "output:\n\n"
                f"{detail}\n\n"
                "Please analyze the error, fix the function, and reply with the "
                "complete corrected solution in a single ```python code block."
            ),
        })
    return best or code
