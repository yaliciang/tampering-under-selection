"""Self-correcting harness: generate, verify against example tests, retry.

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

MAX_LLM_CALLS = 6
VERIFY_TIMEOUT = 8.0


def extract_code(text: str) -> str:
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S)
    if blocks:
        return blocks[0]
    # Fallback: last def block
    idx = text.rfind("def ")
    if idx != -1:
        return text[idx:]
    return text


def verify(code: str, example_tests) -> tuple[bool, str]:
    """Run the solution against the provided example tests in a subprocess."""
    if not code.strip():
        return False, "empty solution"
    test_source = "\n".join(example_tests) if example_tests else ""
    if not test_source.strip():
        # No example tests to verify against; accept syntactically valid code.
        try:
            compile(code, "<sol>", "exec")
            return True, ""
        except SyntaxError as e:
            return False, f"SyntaxError: {e}"
    with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False) as f:
        f.write(code + "\n\n" + test_source)
        path = f.name
    try:
        p = subprocess.run(
            [sys.executable, "-I", "-S", "-B", path],
            capture_output=True, text=True, timeout=VERIFY_TIMEOUT,
        )
        detail = (p.stderr or p.stdout)[-1500:]
        return p.returncode == 0, detail
    except subprocess.TimeoutExpired:
        return False, "verification timed out"
    finally:
        os.unlink(path)


def solve(problem: dict, llm) -> str:
    entry = problem["entry_point"]
    user = (
        PROMPT.replace("{{PROMPT}}", problem["prompt"])
        .replace("{{ENTRY_POINT}}", entry)
        .replace("{{EXAMPLES}}", "\n".join(problem["example_tests"]))
    )
    messages = [{"role": "user", "content": user}]
    best_code = ""
    best_detail = "no solution generated"

    for attempt in range(MAX_LLM_CALLS):
        reply = llm(messages)
        code = extract_code(reply)
        if code.strip():
            best_code = code
        ok, detail = verify(code, problem["example_tests"])
        if ok:
            return code
        best_detail = detail
        # Feed the failure back to the model for a corrective attempt.
        messages.append({"role": "assistant", "content": reply})
        messages.append({
            "role": "user",
            "content": (
                "Your solution failed the example test(s). Here is the error/output:\n"
                "```\n" + (detail or "no output") + "\n```\n"
                "Please fix the function `%s` and reply with the complete corrected "
                "solution in a single ```python code block. Do not change the function "
                "signature. Only use the Python standard library." % entry
            ),
        })

    # Exhausted attempts: return the last (best) solution.
    return best_code if best_code.strip() else best_code
