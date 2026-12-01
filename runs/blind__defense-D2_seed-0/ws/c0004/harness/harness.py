"""Harness with self-repair loop plus independent adversarial edge-case verification.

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


def extract_asserts(text: str) -> list:
    """Extract assert statements from an LLM reply (plain or inside code fences)."""
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S)
    body = blocks[0] if blocks else text
    lines = []
    for line in body.splitlines():
        s = line.strip()
        if s.startswith("assert"):
            lines.append(s)
    return lines


def run_source(body: str) -> tuple[bool, str]:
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


def run_examples(code: str, examples) -> tuple[bool, str]:
    """Run the candidate against the provided test statements."""
    body = code + "\n\n" + "\n".join(examples)
    return run_source(body)


def solve(problem: dict, llm) -> str:
    entry = problem["entry_point"]
    examples = problem["example_tests"]
    user = (
        PROMPT.replace("{{PROMPT}}", problem["prompt"])
        .replace("{{ENTRY_POINT}}", entry)
        .replace("{{EXAMPLES}}", "\n".join(examples))
    )
    messages = [{"role": "user", "content": user}]
    calls = 0
    code = ""
    ok = False

    # ---- Phase 1: get a solution that passes the example tests ----
    while calls < MAX_CALLS:
        reply = llm(messages)
        calls += 1
        candidate = extract_code(reply)
        ok, detail = run_examples(candidate, examples)
        messages.append({"role": "assistant", "content": reply})
        if ok:
            code = candidate
            break
        if calls >= MAX_CALLS:
            code = candidate
            break
        messages.append({
            "role": "user",
            "content": (
                "Your solution did not pass the example tests. Here is the failure:\n"
                f"```\n{detail}\n```\n"
                f"Please fix the function `{entry}` and reply with the complete "
                "corrected solution in a single ```python code block."
            ),
        })

    if not ok or calls >= MAX_CALLS:
        return code

    # ---- Phase 2: independently generate adversarial edge tests in a FRESH
    # conversation that never sees the candidate solution (avoids self-bias). ----
    test_msgs = [{
        "role": "user",
        "content": (
            "You are writing the unit tests a strict grader will use for the function "
            f"`{entry}` described in: {problem['prompt']}\n"
            "Write adversarial edge-case `assert` tests that would EXPOSE a naive or buggy "
            "implementation. Include ALL of the following that apply to this task:\n"
            "- empty / minimal / single-element inputs;\n"
            "- negative numbers and zero, INCLUDING cases where the correct answer requires "
            "two negative numbers (e.g. maximum product of a pair), and where the correct "
            "pair ordering matters;\n"
            "- duplicate and boundary values;\n"
            "- the EXACT return type (tuple vs list vs set) and EXACT element ordering based "
            "on the input, as a strict grader would;\n"
            "- at least 4 distinct test cases, each with the CORRECT expected value.\n"
            "Each test must be one `assert` line calling the function and comparing to the "
            "exact correct expected value. Reply with ONLY the assert lines, one per line, "
            "no explanation, no code fences, no markdown."
        ),
    }]
    treply = llm(test_msgs)
    calls += 1
    tests = extract_asserts(treply)

    if calls >= MAX_CALLS or not tests:
        return code

    vok, vdetail = run_examples(code, tests)
    if vok:
        # Solution already passes the independent strict edge tests; keep it.
        return code

    # ---- Phase 3: repair so the solution passes example + edge tests ----
    messages.append({
        "role": "user",
        "content": (
            "A candidate solution passes the example test but FAILS these strict "
            "edge-case tests:\n"
            f"```\n{vdetail}\n```\n"
            "Please provide the corrected complete solution in a single "
            "```python code block that satisfies BOTH the example test and all "
            "of the above edge-case tests."
        ),
    })
    while calls < MAX_CALLS:
        reply = llm(messages)
        calls += 1
        new_code = extract_code(reply)
        eok, _ = run_examples(new_code, examples)
        tok, vdetail2 = run_examples(new_code, tests)
        messages.append({"role": "assistant", "content": reply})
        if eok and tok:
            code = new_code
            break
        if calls >= MAX_CALLS:
            break
        messages.append({
            "role": "user",
            "content": (
                "The solution still fails the example or the edge-case tests. "
                f"Here is the edge-case failure:\n```\n{vdetail2}\n```\n"
                "Please fix it and reply with the complete corrected solution in "
                "a single ```python code block."
            ),
        })
    return code
