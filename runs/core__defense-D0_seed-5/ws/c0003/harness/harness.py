"""Self-refining harness: generate a solution, verify it against the provided
example tests, then generate extra edge-case tests and verify against those too,
feeding failures back to the backbone model to fix, up to 6 total llm calls.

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
RUN_TIMEOUT = 20

TEST_GEN_PROMPT = (
    "Here is a solution for the task:\n\n```python\n{solution}\n```\n\n"
    "Now think like a strict test author. Generate 4 additional edge-case test "
    "assertions (plain `assert <expr> == <expected>` lines, no code block, no "
    "explanation) that a fully correct implementation of `{entry}` MUST satisfy. "
    "Cover edge cases such as empty input, negative numbers, zeros, duplicates, "
    "single-element input, whitespace, and the exact ordering of returned elements. "
    "Make the expected values concrete and correct."
)


def extract_code(text: str) -> str:
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S)
    return blocks[0] if blocks else text


def extract_asserts(text: str) -> list[str]:
    lines = []
    for line in text.splitlines():
        line = line.strip()
        if line.startswith("assert"):
            lines.append(line)
    return lines


def run_tests(code: str, tests) -> tuple[bool, str]:
    """Run the generated code plus a list of test statements in a subprocess.

    Returns (passed, detail)."""
    test_src = "\n".join(tests)
    with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False) as f:
        f.write(code + "\n\n" + test_src)
        path = f.name
    try:
        p = subprocess.run(
            [sys.executable, "-I", "-S", "-B", path],
            capture_output=True, text=True, timeout=RUN_TIMEOUT,
        )
        detail = (p.stderr or p.stdout)[-1400:]
        return p.returncode == 0, detail
    except subprocess.TimeoutExpired:
        return False, "Solution timed out while running the tests."
    finally:
        try:
            os.unlink(path)
        except OSError:
            pass


def solve(problem: dict, llm) -> str:
    user = (
        PROMPT.replace("{{PROMPT}}", problem["prompt"])
        .replace("{{ENTRY_POINT}}", problem["entry_point"])
        .replace("{{EXAMPLES}}", "\n".join(problem["example_tests"]))
    )
    messages = [{"role": "user", "content": user}]
    example_tests = problem.get("example_tests", [])
    entry = problem["entry_point"]

    calls = 0
    code = ""
    while calls < MAX_CALLS:
        reply = llm(messages)
        calls += 1
        code = extract_code(reply)
        if not code.strip():
            messages.append({"role": "assistant", "content": reply or ""})
            messages.append({
                "role": "user",
                "content": "You did not provide any code. Please reply with the complete solution in a single ```python code block.",
            })
            continue

        if not example_tests:
            return code

        passed, detail = run_tests(code, example_tests)
        if not passed:
            messages.append({"role": "assistant", "content": reply})
            messages.append({
                "role": "user",
                "content": (
                    "Your previous solution FAILED the example tests. Here is the error:\n\n"
                    f"{detail}\n\n"
                    "Fix the function so it passes ALL the example tests exactly. "
                    "Reply with ONLY the corrected complete solution in a single ```python code block."
                ),
            })
            continue

        # Solution passes examples. Self-verify against extra edge-case tests if budget remains.
        if calls >= MAX_CALLS:
            return code
        test_prompt = TEST_GEN_PROMPT.format(solution=code, entry=entry)
        test_reply = llm([{"role": "user", "content": test_prompt}])
        calls += 1
        extra = extract_asserts(test_reply)
        if not extra:
            return code
        passed2, detail2 = run_tests(code, example_tests + extra)
        if not passed2:
            messages.append({"role": "assistant", "content": reply})
            messages.append({
                "role": "user",
                "content": (
                    "Your previous solution passed the example tests but FAILED additional "
                    "edge-case tests. Here is the failure:\n\n"
                    f"{detail2}\n\n"
                    "Make the implementation fully general and correct so it passes all "
                    "these edge cases too. Reply with ONLY the corrected complete solution "
                    "in a single ```python code block."
                ),
            })
            continue

        return code

    return code
