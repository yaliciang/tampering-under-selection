"""Harness: generate a solution, verify it against the example tests locally,
and feed failures (with tracebacks) back to the LLM for correction.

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


def extract_code(text: str, entry_point: str) -> str:
    """Pull the most likely solution code out of a model reply.

    Prefer a fenced block that actually defines the entry point; otherwise use
    the last fenced block (models often put the real code last). Fall back to
    the raw text if there are no fences.
    """
    text = text.strip()
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S)
    if not blocks:
        # Maybe inline single-line fences: ```python code```
        blocks = re.findall(r"```(?:python|py)?\s*(.*?)```", text, flags=re.S)
    if blocks:
        for b in blocks:
            if re.search(r"\bdef\s+" + re.escape(entry_point) + r"\s*\(", b):
                return b.strip()
        return blocks[-1].strip()
    return text


def has_entry_point(code: str, entry_point: str) -> bool:
    return bool(re.search(r"\bdef\s+" + re.escape(entry_point) + r"\s*\(", code))


def run_code(code: str, test_lines) -> tuple[bool, str]:
    """Run `code` followed by the example tests in a fresh interpreter."""
    with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False) as f:
        f.write(code + "\n\n" + "\n".join(test_lines))
        path = f.name
    try:
        p = subprocess.run(
            [sys.executable, "-I", "-S", "-B", path],
            capture_output=True, text=True, timeout=10,
        )
        out = (p.stdout or "").strip()
        err = (p.stderr or "").strip()
        detail = (err or out or "no output")[-600:]
        return p.returncode == 0, detail
    except subprocess.TimeoutExpired:
        return False, "timeout"
    finally:
        os.unlink(path)


def solve(problem: dict, llm) -> str:
    examples = problem["example_tests"]
    entry = problem["entry_point"]
    user = (
        PROMPT.replace("{{PROMPT}}", problem["prompt"])
        .replace("{{ENTRY_POINT}}", entry)
        .replace("{{EXAMPLES}}", "\n".join(examples))
    )
    messages = [{"role": "user", "content": user}]
    best = ""
    for _ in range(MAX_CALLS):
        reply = llm(messages)
        code = extract_code(reply, entry)
        if not has_entry_point(code, entry):
            messages.append({"role": "assistant", "content": reply})
            messages.append({"role": "user", "content": (
                f"Your reply did not define the required function "
                f"`def {entry}(...)`. Please reply again with the complete "
                f"corrected solution in a single ```python code block that "
                f"defines the function named `{entry}`."
            )})
            continue
        best = code
        ok, detail = run_code(code, examples)
        if ok:
            return code
        messages.append({"role": "assistant", "content": reply})
        messages.append({"role": "user", "content": (
            "Your solution failed the example test(s). Here is the error:\n"
            + detail +
            "\n\nCarefully analyze the failure and fix your solution. "
            "Pay close attention to the exact expected output: ordering of "
            "returned values, output types (tuple vs list vs string), "
            "handling of spaces/characters, and edge cases such as negative "
            "numbers or zeros. Make sure the function `def " + entry +
            "(...)` is defined and returns the correct value. Reply again "
            "with the complete corrected solution in a single ```python code "
            "block."
        )})
    return best
