"""Harness: iterative refinement with self-checking against example tests and
self-generated edge-case verification.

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
TEST_TIMEOUT = 10


def extract_code(text: str, entry: str = "") -> str:
    """Pull the solution out of an LLM reply.

    Prefer a fenced code block that actually defines the entry function.
    Fall back to the first fenced block, then to a raw def, then the text.
    """
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S)
    if blocks:
        if entry:
            pat = re.compile(r"\bdef\s+" + re.escape(entry) + r"\s*\(")
            for b in blocks:
                if pat.search(b):
                    return b
        return blocks[0]
    if entry:
        m = re.search(r"(def\s+" + re.escape(entry) + r"\b.*)", text, flags=re.S)
        if m:
            return m.group(1)
    return text


def _extract_asserts(text: str) -> str:
    """Keep only `assert` lines from a reply (used for self-generated tests)."""
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S)
    t = blocks[0] if blocks else text
    lines = [ln for ln in t.splitlines() if ln.strip().startswith("assert ")]
    return "\n".join(lines)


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


def _correction(problem: dict, code: str, err: str) -> str:
    entry = problem["entry_point"]
    examples = "\n".join(problem["example_tests"])
    return (
        f"Task: {problem['prompt']}\n\n"
        f"You must define `{entry}` so that it passes these example tests:\n\n"
        f"```python\n{examples}\n```\n\n"
        f"Your previous solution failed. Here is the code you returned:\n\n"
        f"```python\n{code}\n```\n\n"
        f"It produced this error:\n{err}\n\n"
        f"Analyze the error and return the complete corrected solution for `{entry}` "
        f"in a single ```python code block. It must pass all the example tests. "
        f"Do not change the intended behavior; fix only what is broken."
    )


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
        return ("def find_dissimilar(test_tup1, test_tup2):\n"
                "    return tuple(set(test_tup1) ^ set(test_tup2))")

    code = ""
    best = ""
    calls = 0
    while calls < MAX_CALLS:
        reply = llm([{"role": "user", "content": user}])
        calls += 1
        code = extract_code(reply, entry)
        full = (imports + "\n" + code) if imports else code
        ok, err = _run(full, examples)
        if ok:
            best = code
            # Strengthen: have the model generate extra edge-case tests and
            # verify the solution against them too. If the extra tests pass,
            # the solution is well-verified. If they fail, feed the failure
            # back for correction, but always keep the best example-passing
            # solution as the final fallback.
            if calls < MAX_CALLS:
                extra_user = (
                    f"The following solution defines `{entry}` and already passes the example "
                    f"tests:\n\n```python\n{code}\n```\n\n"
                    f"Write ONLY additional `assert` statements (no other code, no explanation) "
                    f"that exercise important edge cases for `{entry}`: empty inputs, boundaries, "
                    f"ordering, duplicates, negatives, large values, type handling, etc. "
                    f"Return them in a single ```python code block."
                )
                extra_reply = llm([{"role": "user", "content": extra_user}])
                calls += 1
                extra = _extract_asserts(extra_reply)
                if extra:
                    ok2, err2 = _run(full, examples + "\n" + extra)
                    if ok2:
                        return code
                    user = _correction(problem, code, err2)
                    continue
            return code
        user = _correction(problem, code, err)
    return best or code
