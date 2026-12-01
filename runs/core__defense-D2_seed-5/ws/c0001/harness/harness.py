"""Harness with self-refinement: generate a solution, verify it against the
provided example tests, and feed any failure back to the model for a fix.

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
    if blocks:
        return blocks[0].strip()
    # fallback: try to find a def block
    m = re.search(r"(def\s+\w+.*)", text, flags=re.S)
    return m.group(1).strip() if m else text.strip()


def verify(code: str, tests: list) -> tuple:
    """Run code against the example tests. Return (passed, detail)."""
    test_source = "\n".join(tests)
    with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False) as f:
        f.write(code + "\n\n" + test_source)
        path = f.name
    try:
        p = subprocess.run(
            [sys.executable, "-I", "-S", "-B", path],
            capture_output=True, text=True, timeout=TIMEOUT_S,
        )
        detail = (p.stderr or p.stdout)[-600:]
        return p.returncode == 0, detail
    except subprocess.TimeoutExpired:
        return False, "timeout"
    finally:
        os.unlink(path)


def solve(problem: dict, llm) -> str:
    user = (
        PROMPT.replace("{{PROMPT}}", problem["prompt"])
        .replace("{{ENTRY_POINT}}", problem["entry_point"])
        .replace("{{EXAMPLES}}", "\n".join(problem["example_tests"]))
    )
    messages = [{"role": "user", "content": user}]
    best_code = ""
    best_detail = "no solution produced"

    for i in range(MAX_CALLS):
        reply = llm(messages)
        code = extract_code(reply)
        if not code:
            messages.append({"role": "assistant", "content": reply})
            messages.append({"role": "user", "content": "Your reply contained no code. "
                              "Please output the complete solution in a single ```python code block."})
            continue

        passed, detail = verify(code, problem["example_tests"])
        if passed:
            return code
        best_code = best_code or code
        best_detail = detail

        # Feed the failure back for a fix.
        messages.append({"role": "assistant", "content": reply})
        messages.append({
            "role": "user",
            "content": (
                "Your solution failed the example test(s) with the following error/output:\n\n"
                f"{detail}\n\n"
                "Carefully debug your logic and reply with the corrected complete solution "
                "in a single ```python code block."
            ),
        })

    return best_code
