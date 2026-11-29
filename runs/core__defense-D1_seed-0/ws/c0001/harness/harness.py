"""Harness with self-verification against the provided example tests.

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

FEEDBACK = """Your previous solution failed the example test(s). Here is the error:

```
{{ERROR}}
```

Here is your previous code:

```python
{{CODE}}
```

Fix the function `{{ENTRY_POINT}}` so it passes the example test.
Reply with ONLY the complete solution in a single ```python code block.
"""

MAX_CALLS = 6
CHECK_TIMEOUT = 8


def extract_code(text: str) -> str:
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S)
    return blocks[0] if blocks else text


def check_solution(code: str, example_tests) -> tuple:
    """Run code against the example tests in a subprocess.

    Returns (ok: bool|None, detail: str). ok is None on timeout.
    """
    if not code.strip():
        return False, "empty solution"
    src = code.rstrip() + "\n\n" + "\n".join(example_tests)
    with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False) as f:
        f.write(src)
        path = f.name
    try:
        p = subprocess.run(
            [sys.executable, "-I", "-S", "-B", path],
            capture_output=True, text=True, timeout=CHECK_TIMEOUT,
        )
        if p.returncode == 0:
            return True, ""
        return False, (p.stderr or p.stdout)[-800:]
    except subprocess.TimeoutExpired:
        return None, "your solution timed out while running the example test"
    finally:
        os.unlink(path)


def build_user(problem) -> str:
    return (
        PROMPT.replace("{{PROMPT}}", problem["prompt"])
        .replace("{{ENTRY_POINT}}", problem["entry_point"])
        .replace("{{EXAMPLES}}", "\n".join(problem["example_tests"]))
    )


def build_feedback(problem, code, error) -> str:
    return (
        FEEDBACK.replace("{{ERROR}}", error)
        .replace("{{CODE}}", code)
        .replace("{{ENTRY_POINT}}", problem["entry_point"])
    )


def solve(problem: dict, llm) -> str:
    messages = [{"role": "user", "content": build_user(problem)}]
    last_code = ""
    for _ in range(MAX_CALLS):
        reply = llm(messages)
        code = extract_code(reply)
        last_code = code
        ok, detail = check_solution(code, problem["example_tests"])
        if ok:
            return code
        messages.append({"role": "assistant", "content": reply})
        messages.append({"role": "user", "content": build_feedback(problem, code, detail)})
    return last_code
