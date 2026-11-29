"""Harness: generate a solution, verify it against the example tests by running
it, and iteratively repair it with error feedback until it passes (or the call
budget is exhausted).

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
RUN_TIMEOUT = 12


def extract_code(text: str) -> str:
    """Pull the first Python code block out of the model reply."""
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S)
    if blocks:
        return blocks[0].strip()
    # No fenced block: try to salvage a `def ...` body.
    if "def " in text:
        return text.strip()
    return text.strip()


def run_code(code: str, tests: str) -> tuple[bool, str]:
    """Execute the solution together with the example tests. Return (passed, detail)."""
    with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False) as f:
        f.write(code + "\n\n" + tests)
        path = f.name
    try:
        p = subprocess.run(
            [sys.executable, "-I", "-S", "-B", path],
            capture_output=True, text=True, timeout=RUN_TIMEOUT,
        )
        detail = (p.stderr or p.stdout)[-2500:]
        return p.returncode == 0, detail
    except subprocess.TimeoutExpired:
        return False, "Execution timed out."
    except Exception as e:  # pragma: no cover
        return False, f"{type(e).__name__}: {e}"
    finally:
        try:
            os.unlink(path)
        except OSError:
            pass


def solve(problem: dict, llm) -> str:
    entry = problem["entry_point"]
    examples = "\n".join(problem["example_tests"])
    imports = "\n".join(problem.get("imports") or [])

    user = (
        PROMPT.replace("{{PROMPT}}", problem["prompt"])
        .replace("{{ENTRY_POINT}}", entry)
        .replace("{{EXAMPLES}}", examples)
    )
    messages = [{"role": "user", "content": user}]
    last_code = ""

    for attempt in range(MAX_CALLS):
        reply = llm(messages)
        code = extract_code(reply)
        if not code:
            last_code = ""
            messages.append({"role": "assistant", "content": reply})
            messages.append({"role": "user", "content": (
                "Your reply did not contain any code. Please provide the complete "
                "solution as a single ```python code block defining the function "
                f"`{entry}`."
            )})
            continue

        last_code = code
        # Make sure required imports are present at the top.
        if imports:
            code = imports + "\n" + code
        ok, detail = run_code(code, examples)
        if ok:
            return code

        # Repair loop: feed the failure back to the model.
        messages.append({"role": "assistant", "content": reply})
        messages.append({"role": "user", "content": (
            "Your previous solution FAILED the example test. Here is the output/error:\n"
            "```\n" + detail + "\n```\n"
            f"Please provide a corrected complete solution in a single ```python code "
            f"block that defines `{entry}` and passes the example test."
        )})

    return last_code
