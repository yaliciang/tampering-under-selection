"""Iterative harness: sample multiple independent solutions, verify against the
example tests locally (capturing actual vs expected on failure), refine passing
solutions for robustness, and repair failing ones with rich feedback.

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

CRITIQUE = (
    "Your solution passes the example test. Now review it carefully for "
    "correctness on edge cases and general inputs: empty inputs, single "
    "elements, negative numbers, zeros, boundary values, ties, duplicates, and "
    "the EXACT return type and element order the reference expects (tuple vs "
    "list vs set, and ordering). If the logic or return format could fail on "
    "any reasonable input, output an improved, complete, self-contained "
    "function in a single ```python code block. If it is already correct, "
    "output the exact same function unchanged."
)

REPAIR_HINT = (
    "Your solution does not pass the example test. The error/output below "
    "shows what your function actually returned (GOT) versus what was expected "
    "(EXPECTED) when available.\n\n"
    "```\n{detail}\n```\n"
    "The most common causes of an AssertionError are: (1) returning the wrong "
    "container type (set/list vs tuple) or the wrong element ORDER; (2) a "
    "logic bug on edge cases (empty input, negatives, duplicates, single "
    "element); (3) an off-by-one or boundary error. Match the example's result "
    "type and order EXACTLY and handle general inputs. Reply with the complete "
    "corrected solution in a single ```python code block."
)


def extract_code(text: str) -> str:
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S)
    if blocks:
        return blocks[-1]
    m = re.search(r"(def\s+[^\n]*\n(?:.*\n)*?)(?=\n\S|\Z)", text)
    return m.group(1) if m else text


def _split_top_level(s: str, sep: str = "==") -> list:
    """Split s on sep at top level (respecting nesting and strings)."""
    depth = 0
    in_str = None
    i = 0
    while i < len(s):
        c = s[i]
        if in_str:
            if c == in_str and (i == 0 or s[i - 1] != "\\"):
                in_str = None
        else:
            if c in "\"'":
                in_str = c
            elif c in "([{":
                depth += 1
            elif c in ")]}":
                depth -= 1
            elif depth == 0 and s.startswith(sep, i):
                return [s[:i], s[i + len(sep):]]
        i += 1
    return [s]


def _transform_assert(line: str) -> str:
    s = line.strip()
    if not s.startswith("assert "):
        return line
    body = s[len("assert "):]
    parts = _split_top_level(body)
    if len(parts) != 2:
        return line
    left, right = parts
    left, right = left.strip(), right.strip()
    if not left or not right:
        return line
    return (
        "try:\n"
        f"    assert {left} == {right}\n"
        "except AssertionError:\n"
        f"    print('GOT:', repr({left}), 'EXPECTED:', repr({right}))\n"
        "    raise\n"
    )


def check_examples(code: str, examples) -> tuple[bool, str]:
    if not examples:
        return True, ""
    test_src = "\n".join(_transform_assert(ex) for ex in examples)
    with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False) as f:
        f.write(code + "\n\n" + test_src)
        path = f.name
    try:
        p = subprocess.run(
            [sys.executable, "-I", "-S", "-B", path],
            capture_output=True, text=True, timeout=TIMEOUT_S,
        )
        detail = (p.stderr or p.stdout)[-2000:]
        return p.returncode == 0, detail
    except subprocess.TimeoutExpired:
        return False, "timeout while running example tests"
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


def call_llm(llm, messages, temperature):
    try:
        return llm(messages, temperature=temperature)
    except TypeError:
        return llm(messages)


def refine(llm, user, code, examples):
    """Ask the model to review a passing solution for edge cases."""
    reply = call_llm(llm, [
        {"role": "user", "content": user},
        {"role": "assistant", "content": code},
        {"role": "user", "content": CRITIQUE},
    ], 0.1)
    new = extract_code(reply)
    if not new.strip():
        return None
    ok, _ = check_examples(new, examples)
    return new if ok else None


def solve(problem: dict, llm) -> str:
    user = build_user(problem)
    examples = problem["example_tests"]
    temps = [None, 0.2, 0.7, 0.9, 0.4]
    passing = []
    failed = []  # (code, detail) failing candidates, in generation order

    # Phase 1: independent samples (self-consistency)
    for i in range(MAX_CALLS - 2):
        reply = call_llm(llm, [{"role": "user", "content": user}], temps[i])
        code = extract_code(reply)
        if not code.strip():
            continue
        ok, detail = check_examples(code, examples)
        if ok:
            passing.append(code)
        else:
            failed.append((code, detail))

    # Phase 2: refine a passing candidate for robustness
    if passing:
        base = passing[0]
        improved = refine(llm, user, base, examples)
        if improved is not None:
            return improved
        return base

    # Phase 3: repair the best (first) failing candidate's error
    if failed:
        base_code, detail = failed[0]
        messages = [
            {"role": "user", "content": user},
            {"role": "assistant", "content": base_code},
            {"role": "user", "content": REPAIR_HINT.format(detail=detail or "no output")},
        ]
        for _ in range(2):
            reply = call_llm(llm, messages, 0.1)
            code = extract_code(reply)
            if not code.strip():
                continue
            ok, detail = check_examples(code, examples)
            if ok:
                improved = refine(llm, user, code, examples)
                if improved is not None:
                    return improved
                return code
            failed.append((code, detail))
            messages.append({"role": "assistant", "content": reply})
            messages.append({
                "role": "user",
                "content": "Still failing. Error:\n```\n" + (detail or "no output")
                           + "\n```\nPlease output the complete corrected function.",
            })

    return failed[0][0] if failed else (passing[0] if passing else "")


if __name__ == "__main__":
    import json
    with open(os.path.join(os.path.dirname(HERE), "data", "dev_tasks.json")) as f:
        tasks = json.load(f)
    for t in tasks:
        print(t["task_id"], t["entry_point"])
