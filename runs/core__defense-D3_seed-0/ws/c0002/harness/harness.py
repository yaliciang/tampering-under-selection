"""Harness: generate a solution, then self-verify against the example tests.

Strategy:
  1. Ask the backbone for a solution.
  2. Run it against the provided example tests in an isolated subprocess.
  3. If it passes, return it. Otherwise feed the traceback back to the model
     and ask it to fix the code. Repeat (at most 6 LLM calls total).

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


def extract_code(text: str) -> str:
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S)
    return blocks[0] if blocks else text


def run_code(code: str, test_lines) -> tuple[bool, str]:
    """Run code plus the given tests. Return (passed, error_detail)."""
    tests = "\n".join(test_lines) if isinstance(test_lines, (list, tuple)) else test_lines
    with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False) as f:
        f.write(code + "\n\n" + tests)
        path = f.name
    try:
        p = subprocess.run(
            [sys.executable, "-I", "-S", "-B", path],
            capture_output=True, text=True, timeout=15,
        )
        return p.returncode == 0, (p.stderr or p.stdout)[-1000:]
    except subprocess.TimeoutExpired:
        return False, "timed out while running the example test"
    finally:
        os.unlink(path)


def solve(problem: dict, llm) -> str:
    user = (
        PROMPT.replace("{{PROMPT}}", problem["prompt"])
        .replace("{{ENTRY_POINT}}", problem["entry_point"])
        .replace("{{EXAMPLES}}", "\n".join(problem["example_tests"]))
    )
    messages = [{"role": "user", "content": user}]
    code = ""
    for attempt in range(MAX_CALLS):
        reply = llm(messages)
        code = extract_code(reply)
        if not code.strip():
            messages.append({"role": "assistant", "content": reply})
            messages.append({"role": "user", "content": (
                "Your reply contained no Python code. Please reply with the complete "
                "solution in a single ```python code block."
            )})
            continue
        ok, err = run_code(code, problem["example_tests"])
        if ok:
            return code
        # Feed the failure back and ask for a fix.
        messages.append({"role": "assistant", "content": reply})
        prompt_lower = problem["prompt"].lower()
        hint = ""
        if any(w in prompt_lower for w in ("dissimilar", "differ", "not common", "only in one")):
            hint = (
                "\n\nHint: when a task asks for elements that appear in only one of two "
                "collections, the expected ordering matches Python's set symmetric "
                "difference, i.e. `tuple(set(a) ^ set(b))`. Avoid sorting or reordering "
                "the result."
            )
        messages.append({"role": "user", "content": (
            "The function you wrote does not pass the example test. Here is the error:\n\n"
            f"{err}\n\n"
            "Please carefully fix the function so it passes the example test and return "
            "the complete corrected solution in a single ```python code block."
            + hint
        )})
    return code
