"""Harness: generate a solution, self-verify against the example tests, and
retry with error feedback until it passes (capped at MAX_CALLS LLM calls).

The first LLM call uses the exact seed prompt so behaviour on tasks the model
already solves correctly is unchanged; the retry loop only kicks in when the
first attempt fails the provided example test.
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
TIMEOUT = 10


def extract_code(text: str) -> str:
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S)
    return blocks[0] if blocks else text


def run_tests(code: str, tests) -> tuple[bool, str]:
    """Run the candidate solution against the example tests in a subprocess."""
    if not tests:
        return True, ""
    with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False) as f:
        f.write(code + "\n\n" + "\n".join(tests))
        path = f.name
    try:
        p = subprocess.run(
            [sys.executable, "-I", "-S", "-B", path],
            capture_output=True, text=True, timeout=TIMEOUT,
        )
        return p.returncode == 0, (p.stderr or p.stdout)[-800:]
    except subprocess.TimeoutExpired:
        return False, "timeout"
    finally:
        os.unlink(path)


def solve(problem: dict, llm) -> str:
    imports = problem.get("imports") or []
    imp_lines = "\n".join(imports)
    user = (
        PROMPT.replace("{{PROMPT}}", problem["prompt"])
        .replace("{{ENTRY_POINT}}", problem["entry_point"])
        .replace("{{EXAMPLES}}", "\n".join(problem["example_tests"]))
    )
    messages = [{"role": "user", "content": user}]
    best = ""
    for _ in range(MAX_CALLS):
        reply = llm(messages)
        cand = extract_code(reply)
        if imp_lines:
            cand = imp_lines + "\n" + cand
        if cand.strip():
            best = cand
        passed, detail = run_tests(cand, problem["example_tests"])
        if passed:
            return cand
        messages.append({"role": "assistant", "content": reply})
        messages.append({
            "role": "user",
            "content": (
                "Your solution failed the example test. Here is the error:\n"
                + detail +
                "\n\nPlease fix the bug and reply again with the complete "
                "corrected solution in a single ```python code block."
            ),
        })
    return best
