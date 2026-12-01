"""Harness with self-verification: generate a solution, test it against the
example tests (plus additional edge-case tests the model proposes) locally, and
feed any failure back to the model for fixing.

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

MAX_ATTEMPTS = 4
TEST_TIMEOUT = 10


def extract_code(text: str) -> str:
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S)
    if blocks:
        return blocks[0].strip()
    idx = text.find("def ")
    if idx != -1:
        return text[idx:].strip()
    return text.strip()


def extract_asserts(text: str) -> list[str]:
    """Pull standalone assert lines out of the model's test-generation reply."""
    lines = []
    for line in text.splitlines():
        s = line.strip().rstrip(";")
        if s.startswith("assert ") and s.endswith(")"):
            lines.append(s)
    return lines


def run_source(combined: str) -> tuple[bool, str]:
    with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False) as f:
        f.write(combined)
        path = f.name
    try:
        p = subprocess.run(
            [sys.executable, "-I", "-S", "-B", path],
            capture_output=True, text=True, timeout=TEST_TIMEOUT,
        )
        detail = (p.stderr or p.stdout)[-900:]
        return p.returncode == 0, detail
    except subprocess.TimeoutExpired:
        return False, "timeout"
    finally:
        os.unlink(path)


def run_examples(code: str, examples) -> tuple[bool, str]:
    return run_source(code + "\n\n" + "\n".join(examples))


def build_user(problem: dict) -> str:
    return (
        PROMPT.replace("{{PROMPT}}", problem["prompt"])
        .replace("{{ENTRY_POINT}}", problem["entry_point"])
        .replace("{{EXAMPLES}}", "\n".join(problem["example_tests"]))
    )


def build_fix_prompt(problem: dict, code: str, error: str) -> str:
    return (
        f"You previously wrote a solution for the following task:\n\n"
        f"Task: {problem['prompt']}\n\n"
        f"The function must be named `{problem['entry_point']}` and must pass "
        f"this example test:\n\n```python\n{chr(10).join(problem['example_tests'])}\n```\n\n"
        f"Your previous solution was:\n\n```python\n{code}\n```\n\n"
        f"When run against the tests it FAILED with this output:\n\n"
        f"```\n{error}\n```\n\n"
        f"Please carefully diagnose the bug. Pay close attention to edge cases: "
        f"empty inputs, single elements, negative numbers, zeros, duplicates, "
        f"ties, and the exact ordering and type of the returned result (the "
        f"expected result may be returned in a specific order). "
        f"Reply with a single corrected, complete ```python code block defining "
        f"`{problem['entry_point']}` that passes all the tests."
    )


def build_testgen_prompt(problem: dict, code: str) -> str:
    return (
        f"Here is a Python function:\n\n```python\n{code}\n```\n\n"
        f"The function is intended to solve this task: {problem['prompt']!r}\n\n"
        f"Write 5 additional Python assert statements that exercise tricky edge "
        f"cases of this function. Include at least one case with negative "
        f"numbers, one with zeros, one with empty or single-element input, one "
        f"with duplicates, and one that checks the exact ordering/type of the "
        f"returned value. The asserts must be correct for the intended behavior "
        f"of the function. Reply with ONLY the assert statements, one per line, "
        f"no code fences and no prose."
    )


def solve(problem: dict, llm) -> str:
    user = build_user(problem)
    code = ""
    extra = []
    error = ""
    for attempt in range(MAX_ATTEMPTS):
        if attempt == 0:
            messages = [{"role": "user", "content": user}]
        else:
            messages = [{"role": "user", "content": build_fix_prompt(problem, code, error)}]
        reply = llm(messages)
        code = extract_code(reply)

        ok, detail = run_examples(code, problem["example_tests"] + extra)
        if not ok:
            error = detail
            continue

        # Passes all current tests. If we have not yet collected extra edge-case
        # tests from the model, generate them once and keep them for all later
        # attempts so the fix loop is always held to the same high bar.
        if not extra:
            gen = llm([{"role": "user", "content": build_testgen_prompt(problem, code)}])
            extra = extract_asserts(gen)
            if extra:
                ok2, detail2 = run_examples(code, problem["example_tests"] + extra)
                if not ok2:
                    error = detail2
                    continue
        return code
    return code
