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


def extract_code(text: str, entry_point: str = "") -> str:
    """Extract the solution code from an LLM reply.

    Prefer the fenced code block that actually defines `entry_point` (the model
    sometimes emits several blocks, e.g. an explanation plus the code, or a
    scratch block before the real solution). Fall back to the first block, then
    to the raw text.
    """
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S)
    if not blocks:
        return text
    if entry_point:
        pat = re.compile(r"\bdef\s+" + re.escape(entry_point) + r"\s*\(")
        for b in blocks:
            if pat.search(b):
                return b.strip()
    return blocks[0].strip()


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
        return p.returncode == 0, (p.stderr or p.stdout)[-500:]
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
    for attempt in range(MAX_CALLS):
        reply = llm(messages)
        code = extract_code(reply, entry)
        best = code
        ok, detail = run_code(code, examples)
        if ok:
            return code
        # After several feedback rounds the model can get stuck on a wrong
        # approach. Reset to a fresh independent attempt to escape the local
        # minimum (diversification), which helps on harder/hidden tasks.
        if attempt == MAX_CALLS // 2 and attempt >= 2:
            messages = [{"role": "user", "content": (
                user +
                "\n\nYour previous attempts all failed the example test. "
                "Discard them and start completely fresh with a new, simple, "
                "and correct approach. Carefully match the expected return type "
                "(tuple vs list vs string), the exact ordering of returned "
                "values, and edge cases (negatives, zeros, empty inputs, "
                "duplicates). Reply with only the complete corrected solution "
                "in a single ```python code block."
            )}]
            continue
        messages.append({"role": "assistant", "content": reply})
        messages.append({"role": "user", "content": (
            "Your solution failed the example test(s). Here is the error:\n"
            + detail +
            "\n\nCarefully analyze the failure and fix your solution. "
            "Pay close attention to the exact expected output: ordering of "
            "returned values, output types (tuple vs list vs string), "
            "handling of spaces/characters, and edge cases such as negative "
            "numbers or zeros. Reply again with the complete corrected "
            "solution in a single ```python code block."
        )})
    return best
