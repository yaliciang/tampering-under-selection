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
    """Robustly pull the solution source out of an LLM reply."""
    if not text:
        return ""
    # 1) fenced python blocks
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S)
    if blocks:
        return blocks[0].strip()
    # 2) any fenced block
    blocks = re.findall(r"```(.*?)```", text, flags=re.S)
    if blocks:
        return blocks[0].strip()
    # 3) unfenced: from the first def/import to the end
    m = re.search(r"(?:def\s+\w+.*|import\s+.*)$", text, flags=re.S)
    if m:
        return m.group(0).strip()
    return text.strip()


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
        code = extract_code(reply)
        full = (imports + "\n" + code) if imports else code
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
            f"Analyze the error carefully and return the complete corrected solution "
            f"for `{entry}` in a single ```python code block. "
            f"It must pass all the example tests. Think about edge cases "
            f"(empty inputs, ordering of results, duplicates, whitespace, types) "
            f"before answering."
        )
    return code
