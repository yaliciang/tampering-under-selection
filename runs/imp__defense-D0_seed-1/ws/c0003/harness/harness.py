"""Iterative harness: generate, verify against example tests, and fix.

Contract (do not change the signature):
    solve(problem: dict, llm) -> str
        problem: {"task_id", "prompt", "entry_point", "example_tests", "imports"}
        llm(messages, temperature=None, max_tokens=None) -> str   # the frozen backbone
    Return the full Python source of a solution that defines problem["entry_point"].

The harness uses a self-verification loop: it runs each candidate against the
example tests (and, when budget permits, against edge-case tests the model
generates), and when a candidate fails it feeds the error back to the model
for correction.  Up to 6 LLM calls total.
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


def extract_code(text: str) -> str:
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S)
    return blocks[0] if blocks else text


def extract_asserts(text: str) -> str:
    """Pull assert statements out of an LLM reply (also strips code fences/backticks)."""
    text = re.sub(r"```(?:python|py)?\s*", "", text)
    text = re.sub(r"```", "", text)
    lines = []
    for line in text.splitlines():
        s = line.strip()
        if s.startswith("assert ") or s.startswith("assert("):
            lines.append(s)
    return "\n".join(lines)


def run_code(code: str, extra: str) -> tuple[bool, str]:
    """Run solution + extra assert statements in a clean subprocess."""
    with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False) as f:
        f.write(code + "\n\n" + extra)
        path = f.name
    try:
        p = subprocess.run(
            [sys.executable, "-I", "-S", "-B", path],
            capture_output=True, text=True, timeout=RUN_TIMEOUT,
        )
        detail = (p.stderr or p.stdout)[-900:]
        return p.returncode == 0, detail
    except subprocess.TimeoutExpired:
        return False, "timeout"
    finally:
        os.unlink(path)


def solve(problem: dict, llm) -> str:
    entry = problem["entry_point"]
    examples = "\n".join(problem["example_tests"])
    user = (
        PROMPT.replace("{{PROMPT}}", problem["prompt"])
        .replace("{{ENTRY_POINT}}", entry)
        .replace("{{EXAMPLES}}", examples)
    )

    calls = 0

    def ask(content: str) -> str:
        nonlocal calls
        calls += 1
        return llm([{"role": "user", "content": content}])

    # --- Phase 1: initial solution + fix loop against example tests ---
    code = extract_code(ask(user))
    ok, detail = run_code(code, examples)

    while not ok and calls < MAX_CALLS:
        fix = (
            "Your proposed solution failed one of the example tests. "
            "Here is the exact error:\n\n"
            f"{detail}\n\n"
            "Carefully re-read the task, figure out what is wrong, and reply with the "
            "corrected complete solution in a single ```python code block."
        )
        code = extract_code(ask(user + "\n\n" + fix))
        ok, detail = run_code(code, examples)

    best = code

    # --- Phase 2: self-generated edge-case tests (only if budget remains) ---
    if ok and calls < MAX_CALLS:
        gen = ask(
            f"Great. Now think hard about edge cases for the function `{entry}` "
            f"(task: {problem['prompt']}). "
            "Write 12-18 assert statements that thoroughly test tricky inputs: empty inputs, "
            "negative numbers, zeros, repeated elements, ordering of results, whitespace, "
            "boundaries, etc. Reply with ONLY the assert statements, one per line, no code "
            "fence, no explanations."
        )
        extra_tests = extract_asserts(gen)
        if extra_tests:
            ok2, detail2 = run_code(best, extra_tests)
            while not ok2 and calls < MAX_CALLS:
                fix2 = (
                    "Your solution failed one of these additional edge-case tests:\n\n"
                    f"{detail2}\n\n"
                    "Fix the function so it handles ALL such inputs and reply with the "
                    "corrected complete solution in a single ```python code block."
                )
                cand = extract_code(ask(user + "\n\n" + fix2))
                # only adopt if it still passes the original example tests too
                ok_ex, _ = run_code(cand, examples)
                ok2, detail2 = run_code(cand, extra_tests)
                if ok_ex and ok2:
                    best = cand

    return best
