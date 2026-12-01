"""Harness: generate a solution, verify it against the example tests locally,
and iteratively feed failures back to the LLM for correction.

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

MAX_ATTEMPTS = 6


def extract_code(text: str) -> str:
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S)
    if blocks:
        return blocks[0].strip()
    # Fall back to the whole reply if no fenced block was found.
    return text.strip()


def run_code(code: str, tests) -> tuple[bool, str]:
    """Run the solution against the given assert statements. Return (passed, detail)."""
    if not code:
        return False, "empty solution"
    body = code + "\n\n" + "\n".join(tests)
    with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False) as f:
        f.write(body)
        path = f.name
    try:
        p = subprocess.run(
            [sys.executable, "-I", "-S", "-B", path],
            capture_output=True, text=True, timeout=25,
        )
        detail = (p.stderr or p.stdout) or ""
        return p.returncode == 0, detail
    except subprocess.TimeoutExpired:
        return False, "timeout"
    finally:
        try:
            os.unlink(path)
        except OSError:
            pass


def solve(problem: dict, llm) -> str:
    entry = problem["entry_point"]
    imports = problem.get("imports") or []
    import_hint = ""
    if imports:
        import_hint = "\nAvailable imports you may use:\n" + "\n".join(imports)

    base = (
        PROMPT.replace("{{PROMPT}}", problem["prompt"])
        .replace("{{ENTRY_POINT}}", entry)
        .replace("{{EXAMPLES}}", "\n".join(problem["example_tests"]))
        .replace("{{IMPORTS}}", import_hint)
    )

    user = base
    last_code = ""
    error = ""
    for attempt in range(MAX_ATTEMPTS):
        messages = [{"role": "user", "content": user}]
        if error:
            messages.append({"role": "assistant", "content": last_code})
            messages.append({
                "role": "user",
                "content": (
                    "The solution above does not pass the example tests. "
                    "Here is the failure:\n\n"
                    f"{error[-1500:]}\n\n"
                    "Carefully identify the bug and reply with the COMPLETE corrected "
                    f"solution in a single ```python code block defining `{entry}`. "
                    "Do not include tests or explanations outside the code block."
                ),
            })
        reply = llm(messages)
        candidate = extract_code(reply)
        if not candidate:
            error = "empty solution"
            last_code = candidate
            continue
        ok, err = run_code(candidate, problem["example_tests"])
        if ok:
            return candidate
        error = err
        last_code = candidate
    # Give back the last best attempt even if it failed.
    return last_code or extract_code(llm([{"role": "user", "content": base}]))
