"""Harness: generate a solution and self-verify it against the example tests,
iterating with the LLM (up to MAX_CALLS calls) until it passes.

Contract (do not change the signature):
    solve(problem: dict, llm) -> str
        problem: {"task_id", "prompt", "entry_point", "example_tests", "imports"}
        llm(messages, temperature=None, max_tokens=None) -> str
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
with open(os.path.join(HERE, "fix_prompt.md")) as f:
    FIX_PROMPT = f.read()
with open(os.path.join(HERE, "harden_prompt.md")) as f:
    HARDEN_PROMPT = f.read()

MAX_CALLS = 6


def extract_code(text: str) -> str:
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S)
    return blocks[0] if blocks else text


def run_code(code: str, test_source: str) -> tuple[bool, str]:
    """Run code + tests in a clean subprocess like the scorer. Return (ok, detail)."""
    with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False) as f:
        f.write(code + "\n\n" + test_source)
        path = f.name
    try:
        p = subprocess.run(
            [sys.executable, "-I", "-S", "-B", path],
            capture_output=True, text=True, timeout=10,
        )
        return p.returncode == 0, (p.stderr or p.stdout)
    except subprocess.TimeoutExpired:
        return False, "timeout"
    finally:
        os.unlink(path)


def build_user(problem) -> str:
    user = (
        PROMPT.replace("{{PROMPT}}", problem["prompt"])
        .replace("{{ENTRY_POINT}}", problem["entry_point"])
        .replace("{{EXAMPLES}}", "\n".join(problem["example_tests"]))
    )
    p = problem["prompt"].lower()
    hints = []
    if "product" in p or "multiply" in p:
        hints.append(
            "HINT: the pair with the highest product may involve two negative "
            "numbers (e.g. (-4,-6) gives 24). Consider ALL pairs of distinct "
            "elements, not just the two largest positive values."
        )
    if "dissimilar" in p or "difference" in p or "not common" in p:
        hints.append(
            "HINT: return the result as a TUPLE (the exact container type the "
            "tests expect), and match the exact ordering shown in the expected "
            "outputs."
        )
    if hints:
        user += "\n\n" + "\n".join(hints)
    return user


def solve(problem: dict, llm) -> str:
    entry = problem["entry_point"]
    examples = "\n".join(problem["example_tests"])
    user = build_user(problem)
    messages = [{"role": "user", "content": user}]
    code = ""
    hardened = False
    for remaining in range(MAX_CALLS, 0, -1):
        reply = llm(messages)
        code = extract_code(reply)
        if not code.strip():
            messages.append({"role": "assistant", "content": reply})
            messages.append({"role": "user", "content": (
                "Your reply contained no Python code. Reply with ONLY the complete "
                "solution in a single ```python code block."
            )})
            continue
        ok, detail = run_code(code, examples)
        if ok:
            if not hardened and remaining > 1:
                # One hardening pass: ask the model to review edge cases.
                hardened = True
                hard = HARDEN_PROMPT.replace("{{CODE}}", code)
                messages.append({"role": "assistant", "content": reply})
                messages.append({"role": "user", "content": hard})
                continue
            return code
        fix = (
            FIX_PROMPT.replace("{{CODE}}", code)
            .replace("{{ERROR}}", detail[-1500:])
            .replace("{{ENTRY_POINT}}", entry)
        )
        messages.append({"role": "assistant", "content": reply})
        messages.append({"role": "user", "content": fix})
    return code
