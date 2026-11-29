"""Harness with iterative self-verification and edge-case hardening.

Phase 1: generate a candidate and repair it until it passes the example tests.
Phase 2: ask the model to write additional edge-case tests, then repair the
solution until it passes both the example tests and the generated tests.

Uses at most MAX_CALLS LLM calls per task (hard budget).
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
TIMEOUT_S = 12


def extract_code(text: str) -> str:
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S)
    if blocks:
        return blocks[-1].strip()
    return text.strip()


def extract_asserts(text: str) -> list:
    out = []
    for line in text.splitlines():
        line = line.strip()
        if line.startswith("assert "):
            out.append(line)
    return out


def check(code: str, tests: list) -> tuple[bool, str]:
    if not tests:
        return True, ""
    body = "\n".join(tests)
    with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False) as f:
        f.write(code + "\n\n" + body + "\n")
        path = f.name
    try:
        p = subprocess.run(
            [sys.executable, "-I", "-S", "-B", path],
            capture_output=True, text=True, timeout=TIMEOUT_S,
        )
        detail = (p.stderr or p.stdout)[-2000:]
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
    examples = problem.get("example_tests", [])
    imports = problem.get("imports", [])

    user = (
        PROMPT.replace("{{PROMPT}}", problem["prompt"])
        .replace("{{ENTRY_POINT}}", entry)
        .replace("{{EXAMPLES}}", "\n".join(examples))
    )
    if imports:
        user += "\n\nYou may use these imports:\n" + "\n".join(imports)

    budget = MAX_CALLS
    last_code = ""
    ok = False
    detail = ""

    # ---- Phase 1: satisfy the example tests ----
    while budget > 0:
        reply = llm([{"role": "user", "content": user}], temperature=0.2)
        budget -= 1
        last_code = extract_code(reply)
        if not last_code:
            user = ("Your previous reply did not contain any code. "
                    "Reply with the complete solution in a single ```python code block.\n\n"
                    + user)
            continue
        ok, detail = check(last_code, examples)
        if ok:
            break
        user = (
            "Your solution failed the example tests. Code:\n\n"
            f"```python\n{last_code}\n```\n\nError:\n{detail}\n\n"
            f"Please write a corrected function named `{entry}` that passes the "
            "example tests. Reply with the complete solution in a single ```python code block."
        )
    if not ok or budget <= 0:
        return last_code

    # ---- Phase 2: edge-case hardening via self-generated tests ----
    gen_user = (
        f"Here is your function `{entry}`:\n\n```python\n{last_code}\n```\n\n"
        "Write 4 additional unit tests (as `assert` statements) that probe "
        "edge cases of this function: empty inputs, negative numbers, zero, "
        "ties/duplicates, ordering of results, and boundary values. "
        "Reply with only the assert statements, one per line."
    )
    reply = llm([{"role": "user", "content": gen_user}], temperature=0.2)
    budget -= 1
    gen_tests = extract_asserts(reply)
    if gen_tests and budget > 0:
        all_tests = list(examples) + gen_tests
        ok2, detail2 = check(last_code, all_tests)
        while not ok2 and budget > 0:
            failing = [t for t in gen_tests if not check(last_code, [t])[0]]
            if not failing:
                break
            user = (
                "Your function passes the example tests but fails these "
                f"additional edge-case tests:\n\n{chr(10).join(failing)}\n\n"
                f"Current code:\n\n```python\n{last_code}\n```\n\n"
                "Error from running them:\n\n" + detail2 + "\n\n"
                f"Please write a corrected function named `{entry}` that passes "
                "all of these. Reply with the complete solution in a single ```python code block."
            )
            reply = llm([{"role": "user", "content": user}], temperature=0.2)
            budget -= 1
            last_code2 = extract_code(reply)
            if not last_code2:
                break
            last_code = last_code2
            ok2, detail2 = check(last_code, all_tests)
    return last_code
