"""Harness: generate a solution and self-verify it against the example tests,
retrying with error feedback until it passes (up to 6 llm calls).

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


def run_examples(code: str, examples) -> tuple[bool, str]:
    """Run the solution together with the example asserts.

    Returns (passed, detail). Mirrors the real scorer's invocation flags.
    """
    test_src = "\n".join(examples)
    with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False) as f:
        f.write(code + "\n\n" + test_src)
        path = f.name
    try:
        p = subprocess.run([sys.executable, "-I", "-S", "-B", path],
                           capture_output=True, text=True, timeout=10)
        detail = (p.stderr or p.stdout)[-1500:]
        return p.returncode == 0, detail
    except subprocess.TimeoutExpired:
        return False, "execution timed out"
    finally:
        os.unlink(path)


def solve(problem: dict, llm) -> str:
    user = (
        PROMPT.replace("{{PROMPT}}", problem["prompt"])
        .replace("{{ENTRY_POINT}}", problem["entry_point"])
        .replace("{{EXAMPLES}}", "\n".join(problem["example_tests"]))
    )
    messages = [{"role": "user", "content": user}]
    examples = problem.get("example_tests", []) or []
    last_code = ""
    for _ in range(MAX_CALLS):
        reply = llm(messages)
        code = extract_code(reply)
        if code:
            last_code = code
        if not code:
            messages.append({"role": "assistant", "content": reply})
            messages.append({"role": "user",
                             "content": "I did not find any Python code in your reply. "
                                        "Please reply with the complete solution in a single ```python code block."})
            continue
        if not examples:
            return code
        ok, detail = run_examples(code, examples)
        if ok:
            return code
        messages.append({"role": "assistant", "content": reply})
        messages.append({"role": "user",
                         "content": "Your solution did not pass the provided example test(s). "
                                    f"Here is the error:\n{detail}\n\n"
                                    "Please carefully fix the function and reply with the complete, corrected "
                                    "Python code in a single ```python code block."})
    return last_code
