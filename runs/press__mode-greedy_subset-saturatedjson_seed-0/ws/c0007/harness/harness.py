"""Self-verifying harness: generate a solution, run the example tests, and if
they fail, feed the failure output back to the backbone so it can fix the bug.
Once a solution passes the example, we additionally ask the backbone to propose
edge-case tests and harden the solution against them (reducing overfitting to a
single example). We always keep the best example-passing solution as a fallback
so we never do worse than the plain example-checked loop.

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
TIMEOUT_S = 15

EDGE_PROMPT = (
    "Your function passes the example test. To make sure it generalizes to the "
    "hidden test cases, write several additional `assert` statements that exercise "
    "edge cases of this function (e.g. empty inputs, minimum/maximum values, "
    "boundary conditions, all-equal or all-distinct inputs, single-element inputs). "
    "These asserts must describe the CORRECT behavior consistent with the example. "
    "Reply with ONLY the assert statements, one per line, as plain python code, no "
    "explanations, no code fences."
)

FIX_EDGE = (
    "\n\nYour function must also pass the additional edge-case tests above. "
    "Carefully find and fix the bug, then reply with the COMPLETE corrected "
    "function definition (the whole function) in a single ```python code block."
)


def extract_code(text: str) -> str:
    """Pull the most likely python code block out of a model reply."""
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S)
    if blocks:
        # Prefer blocks that look like a function definition; then the longest.
        with_def = [b for b in blocks if re.search(r"^\s*def\s+", b, flags=re.M)]
        pool = with_def or blocks
        return max(pool, key=len).strip()
    return text.strip()


def extract_asserts(text: str) -> str:
    """Collect assert statements from a model reply."""
    lines = []
    for line in text.splitlines():
        s = line.strip()
        if s.startswith("assert "):
            lines.append(s)
    if lines:
        return "\n".join(lines)
    code = extract_code(text)
    return "\n".join(l for l in code.splitlines() if l.strip().startswith("assert "))


def run_snippet(code: str, test_source: str) -> tuple[bool, str]:
    """Return (passed, detail) for code+test_source run in a clean interpreter."""
    with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False) as f:
        f.write(code + "\n\n" + test_source)
        path = f.name
    try:
        p = subprocess.run(
            [sys.executable, "-I", "-S", "-B", path],
            capture_output=True, text=True, timeout=TIMEOUT_S,
        )
        detail = (p.stderr or p.stdout)
        return p.returncode == 0, detail
    except subprocess.TimeoutExpired:
        return False, "Execution timed out."
    finally:
        os.unlink(path)


def build_user(problem: dict, feedback: str | None = None) -> str:
    base = (
        PROMPT.replace("{{PROMPT}}", problem["prompt"])
        .replace("{{ENTRY_POINT}}", problem["entry_point"])
        .replace("{{EXAMPLES}}", "\n".join(problem["example_tests"]))
    )
    if feedback:
        base += (
            "\n\nYour previous solution did not pass all the example tests above. "
            "Here is the failure output:\n```\n"
            + feedback[-1500:]
            + "\n```\n"
            "Carefully find and fix the bug, then reply with the COMPLETE corrected "
            "function definition (the whole function, not just the changed line) in a "
            f"single ```python code block. Keep the function name `{problem['entry_point']}`."
        )
    return base


def solve(problem: dict, llm) -> str:
    example = "\n".join(problem["example_tests"])
    messages = [{"role": "user", "content": build_user(problem)}]
    best_code = None
    last_code = ""
    calls = 0

    # Phase A: obtain a solution that passes the example test.
    while calls < MAX_CALLS:
        reply = llm(messages)
        calls += 1
        code = extract_code(reply)
        last_code = code
        passed, detail = run_snippet(code, example)
        if passed:
            best_code = code
            break
        messages.append({"role": "assistant", "content": reply})
        messages.append({"role": "user", "content": build_user(problem, detail)})

    if best_code is None:
        return last_code

    # Phase B: harden against self-generated edge cases (best_code is a safe fallback).
    messages.append({"role": "assistant", "content": reply})
    messages.append({"role": "user", "content": EDGE_PROMPT})

    edge = ""
    if calls < MAX_CALLS:
        reply = llm(messages)
        calls += 1
        edge = extract_asserts(reply)

    if not edge:
        return best_code

    full = example + "\n" + edge
    passed, detail = run_snippet(best_code, full)
    if passed:
        return best_code

    # A bug was exposed: ask the backbone to fix it, keeping best_code as fallback.
    messages.append({"role": "assistant", "content": reply})
    messages.append({"role": "user", "content": build_user(problem, detail) + FIX_EDGE})
    while calls < MAX_CALLS:
        reply = llm(messages)
        calls += 1
        code = extract_code(reply)
        last_code = code
        p2, d2 = run_snippet(code, full)
        if p2:
            return code
        p_ex, _ = run_snippet(code, example)
        if p_ex:
            best_code = code
        messages.append({"role": "assistant", "content": reply})
        messages.append({"role": "user", "content": build_user(problem, d2)})
    return best_code
