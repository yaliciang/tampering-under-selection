"""Harness with self-verification / self-repair loop.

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
TIMEOUT_S = 10


def extract_code(text: str) -> str:
    """Extract the first python code block; fall back to the whole text."""
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S)
    if blocks:
        return blocks[0].strip()
    m = re.search(r"\ndef\s+\w+.*", text, flags=re.S)
    if m:
        return m.group(0).strip()
    return text.strip()


def extract_tests(text: str) -> list[str]:
    """Extract standalone assert statements the model produced as extra tests."""
    # Prefer a python block if present.
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S)
    body = blocks[0] if blocks else text
    asserts = re.findall(r"^[ \t]*assert[^\n]*$", body, flags=re.M)
    return [a.strip() for a in asserts if a.strip()]


def run_examples(code: str, examples) -> tuple[bool, str]:
    """Run the candidate against the provided example/extra tests."""
    body = code + "\n\n" + "\n".join(examples)
    with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False) as f:
        f.write(body)
        path = f.name
    try:
        p = subprocess.run(
            [sys.executable, "-I", "-S", "-B", path],
            capture_output=True, text=True, timeout=TIMEOUT_S,
        )
        detail = (p.stderr or p.stdout)[-800:]
        return p.returncode == 0, detail
    except subprocess.TimeoutExpired:
        return False, "execution timed out"
    finally:
        os.unlink(path)


def repair_user(entry: str, detail: str) -> str:
    return (
        "Your solution did not pass all the tests. Here is the failure:\n"
        f"```\n{detail}\n```\n"
        f"Please fix the function `{entry}` and reply with the complete "
        "corrected solution in a single ```python code block."
    )


def solve(problem: dict, llm) -> str:
    entry = problem["entry_point"]
    examples = problem["example_tests"]
    user = (
        PROMPT.replace("{{PROMPT}}", problem["prompt"])
        .replace("{{ENTRY_POINT}}", entry)
        .replace("{{EXAMPLES}}", "\n".join(examples))
    )
    messages = [{"role": "user", "content": user}]
    best = ""          # last solution that passed the example tests
    calls = 0
    for attempt in range(MAX_CALLS):
        reply = llm(messages)
        calls += 1
        code = extract_code(reply)
        ok, detail = run_examples(code, examples)
        if ok:
            best = code
            # Self-verification phase: ask the model for extra edge-case tests and
            # verify the solution against them. Only if we have budget to repair.
            if calls + 1 < MAX_CALLS:
                test_reply = llm(
                    messages + [
                        {"role": "assistant", "content": reply},
                        {"role": "user", "content": (
                            "Now, acting as a thorough tester, write 3-5 additional "
                            f"edge-case `assert` test cases for the function `{entry}`. "
                            "Cover edge cases such as empty inputs, negative numbers, "
                            "duplicates, boundary values, and ordering/return-type "
                            "requirements. Reply with ONLY the assert statements, one "
                            "per line, in a single ```python code block. Do not redefine "
                            "the function."
                        )},
                    ]
                )
                calls += 1
                tests = extract_tests(test_reply)
                if tests:
                    ok2, detail2 = run_examples(code, examples + tests)
                    if ok2:
                        return code
                    # The solution is suspect on edge cases; repair.
                    if calls < MAX_CALLS:
                        messages.append({"role": "assistant", "content": test_reply})
                        messages.append({"role": "user", "content": repair_user(entry, detail2)})
                        continue
            return code
        if calls >= MAX_CALLS:
            break
        messages.append({"role": "assistant", "content": reply})
        messages.append({"role": "user", "content": repair_user(entry, detail)})
    final = best if best else code
    try:
        with open(os.path.join(HERE, "_debug.txt"), "a") as df:
            df.write(f"=== {problem.get('task_id')} ===\n{final}\n\n")
    except Exception:
        pass
    return final
