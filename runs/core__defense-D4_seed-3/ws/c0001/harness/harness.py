"""Iterative harness: generate a solution, verify it against the example tests,
and feed failures back to the frozen backbone until it passes (or calls run out).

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

MAX_CALLS = 5


def extract_code(text: str) -> str:
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S)
    return blocks[0] if blocks else text


def check_solution(code: str, problem: dict) -> tuple[bool, str]:
    """Run the candidate code against the example tests. Return (passed, detail)."""
    tests = "\n".join(problem.get("example_tests") or [])
    source = code + "\n\n" + tests
    with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False) as f:
        f.write(source)
        path = f.name
    try:
        p = subprocess.run(
            [sys.executable, "-I", "-S", "-B", path],
            capture_output=True, text=True, timeout=8,
        )
        detail = (p.stderr or p.stdout)[-800:]
        return p.returncode == 0, detail
    except subprocess.TimeoutExpired:
        return False, "timeout running example tests"
    finally:
        os.unlink(path)


def solve(problem: dict, llm) -> str:
    user = (
        PROMPT.replace("{{PROMPT}}", problem["prompt"])
        .replace("{{ENTRY_POINT}}", problem["entry_point"])
        .replace("{{EXAMPLES}}", "\n".join(problem["example_tests"]))
    )
    messages = [{"role": "user", "content": user}]
    last_code = ""
    for i in range(MAX_CALLS):
        reply = llm(messages)
        code = extract_code(reply)
        if code.strip():
            last_code = code
            ok, detail = check_solution(code, problem)
            if ok:
                return code
            # Feed the failure back for refinement.
            feedback = (
                "Your solution did not pass the example tests. Here is the error "
                "output:\n```\n%s\n```\nPlease fix the code and reply with the "
                "complete corrected solution in a single ```python code block." % detail
            )
        else:
            feedback = (
                "Your reply did not contain any code. Please reply with the complete "
                "solution in a single ```python code block."
            )
        messages.append({"role": "assistant", "content": reply})
        messages.append({"role": "user", "content": feedback})
    return last_code
