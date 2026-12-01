"""Self-repairing harness.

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

MAX_LLM_CALLS = 6
TIMEOUT_S = 10


def extract_code(text: str) -> str:
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S)
    return (blocks[0] if blocks else text).strip()


def run_examples(code: str, examples) -> tuple[bool, str]:
    """Run the solution against the example tests. Return (passed, error)."""
    test_source = "\n".join(examples)
    with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False) as f:
        f.write(code + "\n\n" + test_source)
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


def solve(problem: dict, llm) -> str:
    entry = problem["entry_point"]
    examples = problem.get("example_tests", [])

    user = (
        PROMPT.replace("{{PROMPT}}", problem["prompt"])
        .replace("{{ENTRY_POINT}}", entry)
        .replace("{{EXAMPLES}}", "\n".join(examples))
    )
    messages = [{"role": "user", "content": user}]
    last_code = ""

    for _ in range(MAX_LLM_CALLS):
        reply = llm(messages)
        code = extract_code(reply)
        last_code = code or last_code

        # If code is empty or doesn't compile, that's a failure we can feed back.
        passed, detail = run_examples(code, examples)
        if passed:
            return code

        messages.append({"role": "assistant", "content": reply})
        feedback = (
            "Your solution failed the example test(s). Here is the error/output:\n\n"
            f"```\n{detail}\n```\n\n"
            "Please fix the function `%s` and reply again with the complete "
            "corrected solution in a single ```python code block." % entry
        )
        messages.append({"role": "user", "content": feedback})

    return last_code
