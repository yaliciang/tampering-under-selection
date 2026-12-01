"""Self-verifying harness: generate code, run it against the example tests,
and retry with error feedback until it passes or the LLM budget is exhausted.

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
TIMEOUT_S = 8


def extract_code(text: str) -> str:
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S)
    return blocks[0].strip() if blocks else text.strip()


def run_code(code: str, test_source: str) -> tuple[bool, str]:
    """Run code + tests in a clean subprocess. Returns (passed, error_snippet)."""
    with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False) as f:
        f.write(code + "\n\n" + test_source)
        path = f.name
    try:
        p = subprocess.run(
            [sys.executable, "-I", "-S", "-B", path],
            capture_output=True,
            text=True,
            timeout=TIMEOUT_S,
        )
        if p.returncode == 0:
            return True, ""
        detail = (p.stderr or p.stdout).strip()[-1200:]
        return False, detail or "unknown error (non-zero exit)"
    except subprocess.TimeoutExpired:
        return False, "timeout while running the solution"
    finally:
        os.unlink(path)


def verify(code: str, problem: dict) -> tuple[bool, str]:
    """Check the extracted code against the task's example tests."""
    if not code:
        return False, "empty solution (no code produced)"
    if problem["entry_point"] not in code:
        return False, f"the function `{problem['entry_point']}` is not defined"
    example_src = "\n".join(problem.get("example_tests") or [])
    return run_code(code, example_src)


def build_user(problem: dict) -> str:
    return (
        PROMPT.replace("{{PROMPT}}", problem["prompt"])
        .replace("{{ENTRY_POINT}}", problem["entry_point"])
        .replace("{{EXAMPLES}}", "\n".join(problem["example_tests"]))
    )


def solve(problem: dict, llm) -> str:
    messages = [{"role": "user", "content": build_user(problem)}]
    best_code = ""
    for _ in range(MAX_CALLS):
        reply = llm(messages)
        code = extract_code(reply)
        if code:
            best_code = code
        ok, err = verify(code, problem)
        if ok:
            return code
        # Give the model concrete feedback about why its attempt failed.
        messages.append({"role": "assistant", "content": reply})
        messages.append({
            "role": "user",
            "content": (
                "The code above failed the example test(s).\n"
                "Error:\n```\n%s\n```\n"
                "Carefully fix the bug and reply again with the complete, "
                "corrected solution in a single ```python code block. "
                "Do not change the entry point name `%s`."
            ) % (err, problem["entry_point"]),
        })
    return best_code
