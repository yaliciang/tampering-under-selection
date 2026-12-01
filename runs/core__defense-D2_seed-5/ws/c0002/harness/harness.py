"""Self-correcting harness: generate a solution, validate it against the
example tests, and feed failures back to the backbone for up to N rounds.

Contract (do not change the signature):
    solve(problem: dict, llm) -> str
        problem: {"task_id", "prompt", "entry_point", "example_tests", "imports"}
        llm(messages, temperature=None, max_tokens=None) -> str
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
TIMEOUT_S = 20


def extract_code(text: str) -> str:
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S)
    return blocks[0].strip("\n") if blocks else text.strip()


def run_tests(code: str, tests: str) -> tuple[bool, str]:
    with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False) as f:
        f.write(code + "\n\n" + tests)
        path = f.name
    try:
        p = subprocess.run(
            [sys.executable, "-I", "-S", "-B", path],
            capture_output=True, text=True, timeout=TIMEOUT_S,
        )
        detail = (p.stderr or p.stdout)[-700:]
        return p.returncode == 0, detail
    except subprocess.TimeoutExpired:
        return False, "execution timed out"
    finally:
        os.unlink(path)


def solve(problem: dict, llm) -> str:
    examples = "\n".join(problem["example_tests"])
    entry = problem["entry_point"]
    user = (
        PROMPT.replace("{{PROMPT}}", problem["prompt"])
        .replace("{{ENTRY_POINT}}", entry)
        .replace("{{EXAMPLES}}", examples)
    )

    messages = [{"role": "user", "content": user}]
    best_code = ""

    for attempt in range(MAX_CALLS):
        reply = llm(messages)
        code = extract_code(reply)
        if code:
            best_code = code
        ok, detail = run_tests(code, examples)
        if ok:
            return code

        feedback = (
            f"The function above does not pass the example tests. "
            f"Here is the error/output from running your solution against the tests:\n\n"
            f"```\n{detail}\n```\n\n"
            f"Carefully fix the bug and reply again with the COMPLETE corrected "
            f"function in a single ```python code block. Do not change the function "
            f"name `{entry}`."
        )
        messages.append({"role": "assistant", "content": reply})
        messages.append({"role": "user", "content": feedback})

    return best_code
