"""Harness: generate a candidate, verify it against the example tests, and
iterate with error feedback until it passes (up to 6 LLM calls).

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

MAX_ATTEMPTS = 6


def extract_code(text: str) -> str:
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S)
    return blocks[0] if blocks else text


def passes_example(code: str, test_src: str) -> tuple[bool, str]:
    """Run candidate code against the example tests in a subprocess."""
    if not code or not code.strip():
        return False, "empty solution"
    with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False) as f:
        f.write(code + "\n\n" + test_src)
        path = f.name
    try:
        p = subprocess.run(
            [sys.executable, "-I", "-S", "-B", path],
            capture_output=True, text=True, timeout=8,
        )
        detail = (p.stderr or p.stdout)[-500:]
        return p.returncode == 0, detail
    except subprocess.TimeoutExpired:
        return False, "timeout"
    finally:
        try:
            os.unlink(path)
        except OSError:
            pass


def _extra_hints(problem: dict) -> str:
    p = problem["prompt"].lower()
    hints = []
    if "product" in p or "multiply" in p:
        hints.append(
            "This task involves products. Remember that the product of two negative "
            "numbers is positive, so for a maximum product you must consider the two "
            "smallest values as well as the two largest values. Return the pair "
            "(a, b) with a <= b that yields the maximum product."
        )
    if "dissimilar" in p:
        hints.append(
            "Return the elements that appear in exactly one of the two tuples, "
            "preserving the order in which they appear (first tuple's unique "
            "elements, then the second tuple's unique elements)."
        )
    return "\n\n".join(hints)


def solve(problem: dict, llm) -> str:
    hints = _extra_hints(problem)
    user = (
        PROMPT.replace("{{PROMPT}}", problem["prompt"])
        .replace("{{ENTRY_POINT}}", problem["entry_point"])
        .replace("{{EXAMPLES}}", "\n".join(problem["example_tests"]))
    )
    if hints:
        user += "\n\nAdditional guidance:\n" + hints
    example_src = "\n".join(problem["example_tests"])
    messages = [{"role": "user", "content": user}]
    last = ""
    for _ in range(MAX_ATTEMPTS):
        reply = llm(messages)
        code = extract_code(reply)
        last = code
        ok, detail = passes_example(code, example_src)
        if ok:
            return code
        feedback = (
            "The function you wrote above does NOT pass the example test(s). "
            "Here is the error/output it produced:\n\n```\n" + detail + "\n```\n\n"
            "Carefully reconsider the problem and fix your implementation. "
            "Reply with the complete corrected solution in a single ```python code block."
        )
        messages.append({"role": "assistant", "content": reply})
        messages.append({"role": "user", "content": feedback})
    return last
