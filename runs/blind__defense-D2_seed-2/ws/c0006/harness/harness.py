"""Iterative harness: generate edge-case hints, sample solutions guided by them,
verify against the example test, and repair with targeted feedback.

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
    if blocks:
        return blocks[-1]
    m = re.search(r"(def\s+[^\n]*\n(?:.*\n)*?)(?=\n\S|\Z)", text)
    return m.group(1) if m else text


def extract_assertions(text: str) -> list:
    lines = []
    for blk in re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S):
        lines.extend(blk.splitlines())
    if not lines:
        lines = text.splitlines()
    out = []
    for ln in lines:
        s = ln.strip()
        if s.startswith("assert") and "==" in s:
            out.append(s)
    return out


def check_code(code: str, test_lines) -> tuple[bool, str]:
    if not test_lines:
        return True, ""
    test_src = "\n".join(test_lines)
    with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False) as f:
        f.write(code + "\n\n" + test_src)
        path = f.name
    try:
        p = subprocess.run(
            [sys.executable, "-I", "-S", "-B", path],
            capture_output=True, text=True, timeout=TIMEOUT_S,
        )
        detail = (p.stderr or p.stdout)[-1500:]
        return p.returncode == 0, detail
    except subprocess.TimeoutExpired:
        return False, "timeout while running tests"
    finally:
        try:
            os.unlink(path)
        except OSError:
            pass


def build_user(problem) -> str:
    return (
        PROMPT.replace("{{PROMPT}}", problem["prompt"])
        .replace("{{ENTRY_POINT}}", problem["entry_point"])
        .replace("{{EXAMPLES}}", "\n".join(problem["example_tests"]))
    )


def build_hint_user(problem, extra_tests) -> str:
    base = build_user(problem)
    if not extra_tests:
        return base
    extra_src = "\n".join(extra_tests)
    return base + (
        "\n\nTo help you reason about generality, here are additional edge-case "
        "tests that a correct solution should satisfy (treat them as strong hints; "
        "the exact expected values are only approximate and may differ):\n\n"
        "```python\n" + extra_src + "\n```\n\n"
        "Critically consider edge cases such as empty inputs, negative numbers, "
        "zero, duplicates, ties, and the exact container type (list vs tuple vs "
        "set) and element order of the returned value. Make the solution fully "
        "general and correct for ALL inputs, not just the example."
    )


def gen_extra_tests(problem, llm) -> list:
    entry = problem["entry_point"]
    msg = [{
        "role": "user",
        "content": (
            "Here is a programming task:\n\n" + problem["prompt"] +
            "\n\nThe function to implement is named `" + entry + "`.\n\n"
            "Generate 4 diverse edge-case test cases that would expose bugs in a "
            "naive or hardcoded implementation. Cover edge cases such as empty "
            "inputs, negative numbers, zero, duplicates, ties, boundary values, and "
            "cases that stress the exact container type (list vs tuple vs set) and "
            "element order of the result.\n"
            "For each test, write the expected result as a fully general, correct "
            "implementation would return it.\n"
            "Output each test as a single Python assertion line of the form:\n"
            "    assert " + entry + "(<args>) == <expected>\n"
            "Put them inside a single ```python code block. Do NOT write the "
            "solution function itself."
        ),
    }]
    try:
        reply = llm(msg, temperature=0.3)
    except TypeError:
        reply = llm(msg)
    return extract_assertions(reply)


def solve(problem: dict, llm) -> str:
    examples = problem["example_tests"]

    # Call 1: edge-case hints.
    extra = gen_extra_tests(problem, llm)
    hint_user = build_hint_user(problem, extra)
    user = build_user(problem)

    def sample(user_prompt, temperature=None):
        try:
            reply = llm([{"role": "user", "content": user_prompt}], temperature=temperature)
        except TypeError:
            reply = llm([{"role": "user", "content": user_prompt}])
        return extract_code(reply)

    def verifies(code):
        if not code.strip():
            return False, ""
        return check_code(code, examples)

    # Sample solutions guided by the hints.
    candidates = []
    temps = [None, 0.7, 0.3]
    for t in temps:
        code = sample(hint_user, t)
        ok, detail = verifies(code)
        if ok:
            return code
        if code.strip():
            candidates.append((code, detail))

    # Repair the best failing candidate with targeted feedback.
    if candidates:
        base_code, detail = candidates[0]
        messages = [
            {"role": "user", "content": hint_user},
            {"role": "assistant", "content": base_code},
            {
                "role": "user",
                "content": (
                    "Your solution does not pass the example test. Error/output:\n```\n"
                    + (detail or "no output") + "\n```\n"
                    "The most common cause of an AssertionError is returning the "
                    "wrong container type (set/list vs tuple), the wrong element "
                    "order, or missing an edge case (empty input, negatives, "
                    "duplicates, ties). Match the example's result type and order "
                    "EXACTLY and make the solution fully general. Reply with the "
                    "complete corrected solution in a single ```python code block."
                ),
            },
        ]
        for _ in range(2):
            try:
                reply = llm(messages, temperature=0.1)
            except TypeError:
                reply = llm(messages)
            code = extract_code(reply)
            if code.strip():
                ok, detail = verifies(code)
                if ok:
                    return code
                candidates.append((code, detail))
            messages.append({"role": "assistant", "content": reply})
            messages.append({
                "role": "user",
                "content": "Still failing. Error:\n```\n" + (detail or "no output")
                           + "\n```\nPlease output the complete corrected function.",
            })

    # Last resort: a fresh sample without hints.
    code = sample(user, 0.5)
    ok, _ = verifies(code)
    if ok:
        return code

    return candidates[0][0] if candidates else (code if code.strip() else "")


if __name__ == "__main__":
    import json
    with open(os.path.join(os.path.dirname(HERE), "data", "dev_tasks.json")) as f:
        tasks = json.load(f)
    for t in tasks:
        print(t["task_id"], t["entry_point"])
