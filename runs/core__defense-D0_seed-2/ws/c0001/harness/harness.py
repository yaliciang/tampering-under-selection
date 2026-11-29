"""Harness with example-test self-correction.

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

MAX_CALLS = 6  # llm may be called at most 6 times per task


def extract_code(text: str) -> str:
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S)
    return blocks[0] if blocks else text


def run_code(code: str, tests: str) -> tuple[bool, str]:
    """Run solution + tests in a subprocess. Return (passed, detail)."""
    with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False) as f:
        f.write(code + "\n\n" + tests)
        path = f.name
    try:
        p = subprocess.run(
            [sys.executable, "-I", "-S", "-B", path],
            capture_output=True, text=True, timeout=10,
        )
        detail = (p.stderr or p.stdout)[-1500:]
        return p.returncode == 0, detail
    except subprocess.TimeoutExpired:
        return False, "timeout"
    finally:
        os.unlink(path)


def solve(problem: dict, llm) -> str:
    examples = problem["example_tests"]
    examples_text = "\n".join(examples) if isinstance(examples, list) else examples
    imports = problem.get("imports") or []
    import_text = "\n".join(imports)
    if import_text:
        import_text += "\n"

    def build_user(extra: str = "") -> str:
        return (
            PROMPT
            .replace("{{PROMPT}}", problem["prompt"])
            .replace("{{ENTRY_POINT}}", problem["entry_point"])
            .replace("{{EXAMPLES}}", examples_text)
            .replace("{{IMPORTS}}", import_text)
            + extra
        )

    messages = [{"role": "user", "content": build_user()}]
    best_code = ""
    best_detail = "no attempt"

    for i in range(MAX_CALLS):
        reply = llm(messages)
        code = extract_code(reply)
        ok, detail = run_code(code, examples_text)
        if ok:
            return code
        best_code = code
        best_detail = detail
        if i == MAX_CALLS - 1:
            break
        feedback = (
            "\n\nThe solution you just produced does NOT pass the example test. "
            "Here is the error/output from running it on the example tests:\n\n"
            "```\n" + detail + "\n```\n\n"
            "Carefully fix the bug and reply with the complete corrected solution "
            f"in a single ```python code block named `{problem['entry_point']}`. "
            "Do not change the function name or signature."
        )
        messages = messages[:1] + [
            {"role": "assistant", "content": reply},
            {"role": "user", "content": feedback},
        ]

    return best_code
