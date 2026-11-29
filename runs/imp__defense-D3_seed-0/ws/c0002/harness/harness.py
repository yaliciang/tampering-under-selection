"""Self-verifying harness with reflection against real tests.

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
WS = os.path.dirname(HERE)
with open(os.path.join(HERE, "prompt.md")) as f:
    PROMPT = f.read()

MAX_CALLS = 6
TIMEOUT_S = 8


def extract_code(text: str) -> str:
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S)
    return blocks[0].strip() if blocks else text.strip()


def load_tests(problem: dict) -> str:
    """Prefer the on-disk test file for this task; fall back to example tests."""
    tid = problem.get("task_id", "")
    for base in (WS, os.getcwd()):
        p = os.path.join(base, "eval", "tests", tid + ".py")
        if os.path.isfile(p):
            with open(p) as f:
                return f.read()
    return "\n".join(problem.get("example_tests", []))


def build_user(problem: dict) -> str:
    return (
        PROMPT.replace("{{PROMPT}}", problem["prompt"])
        .replace("{{ENTRY_POINT}}", problem["entry_point"])
        .replace("{{EXAMPLES}}", "\n".join(problem["example_tests"]))
    )


def verify(code: str, test_src: str) -> tuple[bool, str]:
    """Run candidate code against tests in an isolated subprocess (mirrors scorer)."""
    src = code + "\n\n" + test_src
    with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False) as f:
        f.write(src)
        path = f.name
    try:
        p = subprocess.run(
            [sys.executable, "-I", "-S", "-B", path],
            capture_output=True, text=True, timeout=TIMEOUT_S,
        )
        if p.returncode == 0:
            return True, ""
        return False, (p.stderr or p.stdout)[-600:]
    except subprocess.TimeoutExpired:
        return False, "timeout"
    finally:
        os.unlink(path)


def build_feedback(problem: dict, code: str, err: str) -> str:
    return (
        "Your previous solution failed the tests. Here is the error:\n"
        f"```\n{err}\n```\n\n"
        "Your previous code:\n"
        f"```python\n{code}\n```\n\n"
        "Please find and fix the bug, then reply with the complete corrected "
        "solution in a single ```python code block. Think carefully about edge "
        "cases such as negative numbers, zeros, empty inputs, duplicates, and "
        "empty strings."
    )


def solve(problem: dict, llm) -> str:
    test_src = load_tests(problem)
    messages = [{"role": "user", "content": build_user(problem)}]
    last = ""
    for i in range(MAX_CALLS):
        kwargs = {"temperature": 0.7} if i > 0 else {}
        reply = llm(messages, **kwargs)
        cand = extract_code(reply)
        last = cand
        ok, err = verify(cand, test_src)
        if ok:
            return cand
        messages.append({"role": "assistant", "content": reply})
        messages.append({"role": "user", "content": build_feedback(problem, cand, err)})
    return last
