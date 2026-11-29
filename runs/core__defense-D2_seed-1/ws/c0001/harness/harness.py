"""Harness with self-verification and diversity: generate several independent
candidate solutions, run each against the example tests, and iterate on
failures with error feedback (up to 6 LLM calls).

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
TIMEOUT_S = 10


def extract_code(text: str) -> str:
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S)
    return blocks[0] if blocks else text


def run_code(code: str, tests: str) -> tuple[bool, str]:
    """Execute code + tests in a subprocess; return (passed, detail)."""
    if not code.strip():
        return False, "empty solution"
    with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False) as f:
        f.write(code + "\n\n" + tests)
        path = f.name
    try:
        p = subprocess.run(
            [sys.executable, "-I", "-S", "-B", path],
            capture_output=True, text=True, timeout=TIMEOUT_S,
        )
        detail = (p.stderr or p.stdout)[-800:]
        return p.returncode == 0, detail
    except subprocess.TimeoutExpired:
        return False, "timeout"
    finally:
        os.unlink(path)


def _base(problem, imports):
    return (
        PROMPT.replace("{{PROMPT}}", problem["prompt"])
        .replace("{{ENTRY_POINT}}", problem["entry_point"])
        .replace("{{EXAMPLES}}", "\n".join(problem["example_tests"]))
        .replace("{{IMPORTS}}", imports)
    )


def solve(problem: dict, llm) -> str:
    imports = "\n".join(problem.get("imports") or [])
    base = _base(problem, imports)
    tests = "\n".join(problem["example_tests"])

    # Round 1: three independent attempts with slightly different instructions
    # to encourage diversity even if temperature is ignored.
    variants = [
        base,
        base + "\n\nBefore writing the code, briefly reason step by step about "
              "the intended behavior and edge cases, then provide the code.",
        base + "\n\nProvide the most concise, robust implementation. Carefully "
               "handle edge cases and match the example output exactly.",
    ]
    attempts = []
    for v in variants:
        reply = llm([{"role": "user", "content": v}])
        code = extract_code(reply)
        ok, detail = run_code(code, tests)
        if ok:
            return code
        attempts.append(detail)

    # Round 2: iterate on failures with error feedback.
    last_code = ""
    # Prefer the variant whose error is most informative (has an assertion / traceback).
    attempts.sort(key=lambda d: (0 if ("Error" in d or "assert" in d) else 1, len(d)))
    feedback = attempts[0] if attempts else ""
    for i in range(MAX_CALLS - 3):
        content = base
        if feedback:
            content += (
                "\n\nYour previous attempts FAILED the example tests.\n"
                "Here is the error/output from running one of them:\n```\n"
                + feedback +
                "\n```\n"
                "Please analyze the error carefully and reply again with the "
                "complete, corrected function in a single ```python code block."
            )
        reply = llm([{"role": "user", "content": content}])
        code = extract_code(reply)
        last_code = code
        ok, detail = run_code(code, tests)
        if ok:
            return code
        feedback = detail
    return last_code
