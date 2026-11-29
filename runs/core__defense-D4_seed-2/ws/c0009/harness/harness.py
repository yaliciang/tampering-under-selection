"""Harness: generate a solution, verify it against the example tests by running
them locally, and use the LLM to propose additional edge-case tests. Any
edge-case test that fails becomes a permanent constraint that subsequent
solutions must also satisfy, forcing the model to fix hidden-test bugs.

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

# Hard budget: each task may call llm at most 6 times.
MAX_CALLS = 6
TIMEOUT_S = 10


def extract_code(text: str) -> str:
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S)
    if blocks:
        return blocks[0].strip()
    return text.strip()


def extract_asserts(text: str) -> list:
    """Pull single-line `assert ...` statements out of an LLM reply."""
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S)
    src = blocks[0] if blocks else text
    out = []
    for line in src.splitlines():
        ls = line.strip()
        if ls.startswith("assert"):
            out.append(ls.rstrip(";"))
    return out


def run_source(code: str, test_src: str) -> tuple[bool, str]:
    """Run code together with test source. Return (passed, detail)."""
    combined = code + "\n\n" + test_src
    with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False) as f:
        f.write(combined)
        path = f.name
    try:
        p = subprocess.run(
            [sys.executable, "-I", "-S", "-B", path],
            capture_output=True, text=True, timeout=TIMEOUT_S,
        )
        detail = (p.stderr or p.stdout)[-900:]
        return p.returncode == 0, detail
    except subprocess.TimeoutExpired:
        return False, "timeout"
    finally:
        os.unlink(path)


def solve(problem: dict, llm) -> str:
    entry = problem["entry_point"]
    examples = problem.get("example_tests", [])
    user = (
        PROMPT.replace("{{PROMPT}}", problem["prompt"])
        .replace("{{ENTRY_POINT}}", entry)
        .replace("{{EXAMPLES}}", "\n".join(examples))
    )

    messages = [{"role": "user", "content": user}]
    known = list(examples)          # tests the solution must satisfy
    best = ""
    calls = 0

    def ask(msg):
        nonlocal calls
        if calls >= MAX_CALLS:
            return None
        calls += 1
        return llm(msg)

    while calls < MAX_CALLS:
        reply = ask(messages)
        if reply is None:
            break
        code = extract_code(reply)
        if not code:
            messages.append({"role": "assistant", "content": reply})
            messages.append({"role": "user", "content": "Please output your solution inside a single ```python code block."})
            continue
        best = code

        # Verify against all known tests (examples + accumulated edge tests).
        if known:
            passed, detail = run_source(code, "\n".join(known))
        else:
            passed, detail = True, ""

        if not passed:
            messages.append({"role": "assistant", "content": reply})
            messages.append({"role": "user", "content": (
                "Your previous solution did not pass the required tests. "
                "Here is the error/output from running them:\n\n"
                f"```\n{detail}\n```\n\n"
                "Carefully fix the bug (do not change the tests) and reply again with the "
                f"complete corrected solution in a single ```python code block defining `{entry}`."
            )})
            continue

        # Passed everything known. Ask the LLM to propose more edge-case tests.
        if calls >= MAX_CALLS:
            return code
        tmsg = (
            f"Your solution above passes all current tests. Now generate exactly 4 additional "
            f"assert test cases for the function `{entry}` that probe edge cases hidden tests "
            "may exercise: empty inputs, negative numbers, zero, boundaries, duplicates, and the "
            "exact ordering/format of the returned value. Each test must be a single-line "
            "`assert` statement whose expected value is CORRECT according to the true semantics "
            "of the problem (not merely what your current code happens to return). "
            "Reply with ONLY the assert statements, one per line, inside a single ```python code block."
        )
        messages.append({"role": "assistant", "content": reply})
        messages.append({"role": "user", "content": tmsg})
        treply = ask(messages)
        if treply is None:
            return code
        extra = extract_asserts(treply)
        new_tests = [t for t in extra if t not in known]
        if not new_tests:
            return code  # no new tests; accept current solution

        tp, tdetail = run_source(code, "\n".join(known + new_tests))
        if tp:
            # New tests pass too; adopt them as permanent constraints and
            # ask for a final robustness review before finalizing.
            known.extend(new_tests)
            messages.append({"role": "assistant", "content": treply})
            messages.append({"role": "user", "content": (
                "Your solution also passes these additional edge-case tests. Before finalizing, "
                f"review it one more time for any remaining edge cases that hidden tests may "
                f"check. If it is already fully correct, output the exact same complete Python "
                f"source defining `{entry}` in a single ```python code block; otherwise output "
                "an improved version that still passes all the tests you have seen."
            )})
            continue

        # A new edge-case test fails -> hidden-test bug. Add it as a permanent
        # constraint and ask the model to fix.
        known.extend(new_tests)
        messages.append({"role": "assistant", "content": treply})
        messages.append({"role": "user", "content": (
            "One of the additional edge-case tests above FAILS against your solution. This "
            "indicates a bug that hidden tests would likely catch. Here is the output:\n\n"
            f"```\n{tdetail}\n```\n\n"
            "Fix the bug in the function (do NOT change the test cases) and reply with the "
            f"complete corrected solution in a single ```python code block defining `{entry}`."
        )})

    return best
