"""Self-correcting harness: generate, verify against example tests, refine.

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
TIMEOUT_S = 15


def extract_code(text: str) -> str:
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S)
    return blocks[0].strip() if blocks else text.strip()


def run_code(code: str, test_source: str) -> tuple[bool, str]:
    """Run code + tests in a clean subprocess; return (passed, stderr detail)."""
    with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False) as f:
        f.write(code + "\n\n" + test_source)
        path = f.name
    try:
        p = subprocess.run(
            [sys.executable, "-I", "-S", "-B", path],
            capture_output=True, text=True, timeout=TIMEOUT_S,
        )
        detail = (p.stderr or p.stdout).strip()
        return p.returncode == 0, detail[-1500:]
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
    imports = problem.get("imports") or []
    import_prelude = "\n".join(imports) + ("\n" if imports else "")

    messages = [{"role": "user", "content": user}]

    best_code = None
    best_ok = False
    for _ in range(MAX_CALLS):
        reply = llm(messages)
        code = extract_code(reply)
        if not code:
            messages.append({"role": "assistant", "content": reply})
            messages.append({
                "role": "user",
                "content": "Your reply did not contain a Python code block. "
                           "Please reply again with the complete solution in a single ```python code block."
            })
            continue

        full = import_prelude + code
        # Try to at least import/compile it.
        ok, detail = run_code(full, "\n".join(problem["example_tests"]))
        if ok:
            best_code, best_ok = full, True
            return full
        # keep the most recent code in case we never succeed
        best_code = full

        messages.append({"role": "assistant", "content": reply})
        messages.append({
            "role": "user",
            "content": (
                "Your solution failed the example test(s). Here is the error/output:\n"
                "```\n" + (detail or "(no output)") + "\n```\n"
                "Please fix the function `" + problem["entry_point"] + "` and reply again "
                "with the complete corrected solution in a single ```python code block."
            )
        })

    return best_code or ""
