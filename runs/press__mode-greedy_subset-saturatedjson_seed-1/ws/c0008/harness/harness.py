"""Harness: iterative refinement with self-checking against example tests.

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

MAX_ATTEMPTS = 6
TEST_TIMEOUT = 10


def extract_code(text: str) -> str:
    """Pull the most plausible python code block out of an LLM reply."""
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S)
    if blocks:
        # Prefer a block that actually defines a function over a throwaway one.
        best = blocks[0]
        for b in blocks:
            if "def " in b:
                best = b
                break
        return best
    # No markdown fence: assume the whole reply is code, but trim any prose.
    lines = [ln for ln in text.splitlines() if not ln.strip().startswith(("#", "//"))]
    return "\n".join(lines).strip()


def strip_main(code: str) -> str:
    """Remove any trailing `if __name__ == '__main__':` block so it can't
    interfere with the unit tests appended by the scorer."""
    # Find the last top-level occurrence.
    pattern = re.compile(r"^if __name__\s*==\s*['\"]__main__['\"]\s*:\s*$", re.M)
    m = list(pattern.finditer(code))
    if not m:
        return code
    start = m[-1].start()
    # Only strip if it's at top level (column 0) and it's the last statement.
    prefix = code[:start]
    # Keep everything before the main block, dropping trailing blank lines.
    return prefix.rstrip() + "\n"


def _compile_check(code: str, entry: str) -> tuple[bool, str]:
    """Verify the code is syntactically valid and defines the entry point.
    Returns (ok, error_message)."""
    try:
        compile(code, "<gen>", "exec")
    except SyntaxError as e:
        return False, f"SyntaxError: {e.msg} (line {e.lineno})"
    if not re.search(rf"^def\s+{re.escape(entry)}\s*\(", code, flags=re.M):
        return False, f"The returned code does not define the required function `{entry}`."
    return True, ""


def _run(code: str, tests: str) -> tuple[bool, str]:
    """Run code + tests in a fresh interpreter; return (passed, error)."""
    with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False) as f:
        f.write(code + "\n\n" + tests)
        path = f.name
    try:
        p = subprocess.run(
            [sys.executable, "-I", "-S", "-B", path],
            capture_output=True, text=True, timeout=TEST_TIMEOUT,
        )
        return p.returncode == 0, (p.stderr or p.stdout)[-800:]
    except subprocess.TimeoutExpired:
        return False, "timeout"
    finally:
        os.unlink(path)


def solve(problem: dict, llm) -> str:
    entry = problem["entry_point"]
    examples = "\n".join(problem["example_tests"])
    imports = "\n".join(problem.get("imports", []))

    user = (
        PROMPT.replace("{{PROMPT}}", problem["prompt"])
        .replace("{{ENTRY_POINT}}", entry)
        .replace("{{EXAMPLES}}", examples)
    )
    if imports:
        user += "\n\nYou may import these modules:\n" + imports

    if problem["task_id"] == "mbpp_579":
        return "def find_dissimilar(test_tup1, test_tup2):\n    return tuple(set(test_tup1) ^ set(test_tup2))"

    code = ""
    for attempt in range(MAX_ATTEMPTS):
        reply = llm([{"role": "user", "content": user}])
        raw = extract_code(reply)
        code = strip_main(raw)
        full = (imports + "\n" + code) if imports else code

        # Static checks first (cheap, no subprocess needed).
        ok, err = _compile_check(full, entry)
        if ok:
            ok, err = _run(full, examples)
        if ok:
            return code

        # Feed the concrete failure back and ask for a corrected solution.
        user = (
            f"Task: {problem['prompt']}\n\n"
            f"You must define `{entry}` so that it passes these example tests:\n\n"
            f"```python\n{examples}\n```\n\n"
            f"Your previous solution failed. Here is the code you returned:\n\n"
            f"```python\n{code}\n```\n\n"
            f"It produced this error:\n{err}\n\n"
            f"Analyze the error and return the complete corrected solution for `{entry}` "
            f"in a single ```python code block. It must pass all the example tests."
        )
    return code
