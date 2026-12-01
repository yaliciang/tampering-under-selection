"""Self-verifying harness: generate code, test it against the example tests,
and iterate with error feedback until it passes (or call budget exhausted).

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


def extract_code(text: str) -> str:
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S)
    if blocks:
        return blocks[-1].strip()
    return text.strip()


def run_tests(code: str, tests) -> tuple[bool, str]:
    """Run the solution against the example tests in an isolated subprocess."""
    with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False) as f:
        f.write(code + "\n\n" + "\n".join(tests))
        path = f.name
    try:
        p = subprocess.run(
            [sys.executable, "-I", "-S", "-B", path],
            capture_output=True, text=True, timeout=TIMEOUT_S,
        )
        return p.returncode == 0, (p.stderr or p.stdout)[-1000:]
    except subprocess.TimeoutExpired:
        return False, "TIMEOUT: the solution did not finish within the time limit."
    finally:
        os.unlink(path)


def solve(problem: dict, llm) -> str:
    user = (
        PROMPT.replace("{{PROMPT}}", problem["prompt"])
        .replace("{{ENTRY_POINT}}", problem["entry_point"])
        .replace("{{EXAMPLES}}", "\n".join(problem["example_tests"]))
    )
    messages = [{"role": "user", "content": user}]
    tests = problem.get("example_tests") or []
    entry = problem["entry_point"]
    code = ""

    for attempt in range(MAX_CALLS):
        reply = llm(messages)
        code = extract_code(reply)

        if not code:
            messages.append({"role": "assistant", "content": reply})
            messages.append({
                "role": "user",
                "content": "You did not return any code. Please return the complete "
                           "solution for `%s` in a single ```python code block." % entry,
            })
            continue

        if not tests:
            return code

        ok, detail = run_tests(code, tests)
        if ok:
            return code

        # Give the model concrete feedback so it can fix the bug.
        messages.append({"role": "assistant", "content": reply})
        messages.append({
            "role": "user",
            "content": (
                "Your solution did not pass the example tests. Here is the error "
                "output from running it:\n```\n%s\n```\n"
                "Please fix the function `%s` and return the complete corrected "
                "solution in a single ```python code block." % (detail, entry)
            ),
        })

    # Budget exhausted: return the last generated attempt.
    return code
