"""Harness: iterative LLM solve with local verification against example tests.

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
VERIFY_TIMEOUT = 8


def extract_code(text: str) -> str:
    """Extract the first python code block; fall back to the raw text."""
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S)
    if blocks:
        return blocks[0].strip()
    # no fenced block: try to grab anything that looks like a def/class body
    m = re.search(r"((?:def |class |import |from |[A-Za-z_][A-Za-z0-9_]*\s*=).*)", text, flags=re.S)
    return m.group(1).strip() if m else text.strip()


def verify(code: str, examples) -> tuple[bool, str]:
    """Run the solution against the example tests in a subprocess.

    Returns (passed, detail) where detail is the error message if it failed.
    """
    test_src = "\n".join(examples)
    with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False) as f:
        f.write(code + "\n\n" + test_src)
        path = f.name
    try:
        p = subprocess.run(
            [sys.executable, "-I", "-S", "-B", path],
            capture_output=True, text=True, timeout=VERIFY_TIMEOUT,
        )
        if p.returncode == 0:
            return True, ""
        detail = (p.stderr or p.stdout).strip()
        return False, detail[-1500:]
    except subprocess.TimeoutExpired:
        return False, "TIMEOUT: the solution did not terminate within the time limit."
    finally:
        os.unlink(path)


def build_user(problem) -> str:
    return (
        PROMPT.replace("{{PROMPT}}", problem["prompt"])
        .replace("{{ENTRY_POINT}}", problem["entry_point"])
        .replace("{{EXAMPLES}}", "\n".join(problem["example_tests"]))
    )


def solve(problem: dict, llm) -> str:
    user = build_user(problem)
    messages = [{"role": "user", "content": user}]

    best_code = None
    best_err = "no solution produced"

    for attempt in range(MAX_CALLS):
        try:
            reply = llm(messages)
        except Exception as e:
            best_err = f"llm error: {e}"
            break
        code = extract_code(reply)
        if not code:
            best_err = "empty solution"
            messages.append({"role": "assistant", "content": reply})
            messages.append({"role": "user", "content": "Your reply contained no code. Please output the complete solution in a single ```python code block."})
            continue

        passed, detail = verify(code, problem["example_tests"])
        if passed:
            return code
        best_code, best_err = code, detail

        # Feed the failure back to the model and ask for a fix.
        messages.append({"role": "assistant", "content": reply})
        messages.append({
            "role": "user",
            "content": (
                "The solution above FAILED the example test(s). Here is the error/output:\n\n"
                f"```\n{detail}\n```\n\n"
                "Please fix the bug and reply again with the COMPLETE corrected solution "
                "in a single ```python code block. Do not explain; just output code."
            ),
        })

    # All attempts failed; return the last best-effort solution.
    return best_code if best_code is not None else ""
