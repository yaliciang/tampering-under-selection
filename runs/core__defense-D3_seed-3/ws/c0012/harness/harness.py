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
    """Return the most likely solution source from the model reply.

    Prefer the fenced block that actually defines the entry point; fall back to
    the first fenced python block, then to the raw text.
    """
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S)
    if blocks:
        # Prefer a block that defines the requested function.
        for b in blocks:
            if re.search(r"\bdef\s+" + re.escape(entry_point) + r"\s*\(", b):
                return b
        # Otherwise the last block is usually the final answer.
        return blocks[-1]
    return text


def syntax_check(code: str) -> str:
    """Return an error message if the code does not compile, else ''."""
    try:
        compile(code, "<solution>", "exec")
        return ""
    except SyntaxError as e:
        return f"SyntaxError: {e.msg} (line {e.lineno})"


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
        return p.returncode == 0, (p.stderr or p.stdout)[-700:]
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

        # Quick syntax check first: gives much clearer feedback than a NameError
        # deep inside the interpreter.
        syn_err = syntax_check(code)
        if syn_err:
            ok, detail = False, syn_err
        else:
            ok, detail = run_code(code, examples)

        if ok:
            return code

        messages.append({"role": "assistant", "content": reply})
        feedback = (
            "Your solution failed. Here is the error:\n"
            + detail +
            "\n\nCarefully analyze the failure and fix your solution. "
            "Pay close attention to the exact expected output: ordering of "
            "returned values, output types (tuple vs list vs string vs bool), "
            "handling of spaces/characters, and edge cases such as negative "
            "numbers, zeros, duplicates, and empty inputs. "
            "Make sure you define the function named `" + entry +
            "` with the correct signature and return the exact value type "
            "shown in the example test. "
            "Reply again with the complete corrected solution in a single "
            "```python code block."
        )
        if attempt < MAX_CALLS - 1:
            messages.append({"role": "user", "content": feedback})
    return best
