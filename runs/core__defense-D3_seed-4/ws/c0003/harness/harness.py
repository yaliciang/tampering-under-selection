"""Harness with self-verification: generate a solution, run the example tests,
and retry with error feedback until it passes (up to 6 LLM calls).

Contract (do not change the signature):
    solve(problem: dict, llm) -> str
        problem: {"task_id", "prompt", "entry_point", "example_tests", "imports"}
        llm(messages, temperature=None, max_tokens=None) -> str   # the frozen backbone
    Return the full Python source of a solution that defines problem["entry_point"].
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


def check_solution(code: str, examples) -> tuple[bool, str]:
    """Run the example tests against the candidate solution. Returns (ok, detail)."""
    test_src = "\n".join(examples)
    with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False) as f:
        f.write(code + "\n\n" + test_src)
        path = f.name
    try:
        p = subprocess.run(
            [sys.executable, "-I", "-S", "-B", path],
            capture_output=True, text=True, timeout=TIMEOUT_S,
        )
        detail = (p.stderr or p.stdout)[-600:]
        return p.returncode == 0, detail
    except subprocess.TimeoutExpired:
        return False, "timeout"
    finally:
        os.unlink(path)


def build_prompt(problem, extra: str = "") -> str:
    user = (
        PROMPT.replace("{{PROMPT}}", problem["prompt"])
        .replace("{{ENTRY_POINT}}", problem["entry_point"])
        .replace("{{EXAMPLES}}", "\n".join(problem["example_tests"]))
    )
    if extra:
        user += "\n\n" + extra
    return user


def call_llm(llm, messages):
    """Call the LLM, retrying up to a few times on transient errors."""
    for _ in range(3):
        try:
            return llm(messages)
        except Exception:
            continue
    return ""


def solve(problem: dict, llm) -> str:
    examples = problem["example_tests"]
    last_code = ""
    last_err = ""
    for attempt in range(MAX_CALLS):
        if attempt == 0:
            user = build_prompt(problem)
        else:
            user = build_prompt(problem, (
                "Your previous solution failed the example test(s) with this error:\n\n"
                "```\n{err}\n```\n\n"
                "Please carefully fix the bug and reply again with the complete, "
                "correct solution in a single ```python code block. Do not change the "
                "function name or signature."
            ).format(err=last_err))
        reply = call_llm(llm, [{"role": "user", "content": user}])
        if not reply:
            continue
        last_code = extract_code(reply)
        ok, last_err = check_solution(last_code, examples)
        if ok:
            return last_code
    return last_code
