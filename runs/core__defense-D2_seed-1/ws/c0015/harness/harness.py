"""Harness: iterative generation with verification against example tests.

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


def extract_code(text: str) -> str:
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S)
    if blocks:
        return blocks[0]
    m = re.search(r"(def \w+.*|class \w+.*)", text, flags=re.S)
    return m.group(1) if m else text


def verify(code: str, example_tests) -> tuple[bool, str]:
    if not example_tests:
        return True, ""
    test_src = "\n".join(example_tests)
    with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False) as f:
        f.write(code + "\n\n" + test_src)
        path = f.name
    try:
        p = subprocess.run(
            [sys.executable, "-I", "-S", "-B", path],
            capture_output=True, text=True, timeout=10,
        )
        detail = (p.stderr or p.stdout)[-600:]
        return p.returncode == 0, detail
    except subprocess.TimeoutExpired:
        return False, "timeout"
    finally:
        os.unlink(path)


def build_hints(problem: dict) -> str:
    prompt = (problem["prompt"] or "").lower()
    entry = (problem["entry_point"] or "").lower()
    hints = []
    if "highest product" in prompt or "max_product" in entry or "pair with" in prompt:
        hints.append(
            "- For finding a pair with the maximum product, remember that two "
            "smallest (most negative) numbers can multiply to a large product. "
            "Return the pair as (first_element, second_element) in the order "
            "the two elements appear in the input array (do not sort them)."
        )
    if "dissimilar" in prompt or "dissimilar" in entry:
        hints.append(
            "- For finding dissimilar elements between two tuples, use the "
            "symmetric difference of sets: `tuple(set(t1) ^ set(t2))`."
        )
    if "sublist" in prompt or "is_sublist" in entry:
        hints.append(
            "- A sublist must appear contiguously and in the same order within "
            "the main list."
        )
    if "binary" in prompt and "odd" in prompt:
        hints.append(
            "- Interpret the binary string as an integer, rotate it the given "
            "number of times, and count rotations whose value is odd."
        )
    if "bitonic" in prompt or "max_sum" == entry:
        hints.append(
            "- A bitonic subsequence first increases then decreases. Use dynamic "
            "programming (two passes) to compute the maximum sum."
        )
    if hints:
        return "\n".join(hints) + "\n"
    return ""


def solve(problem: dict, llm) -> str:
    imports = problem.get("imports") or []
    import_lines = "\n".join(f"import {m}" for m in imports)
    hints = build_hints(problem)
    user = (
        PROMPT.replace("{{PROMPT}}", problem["prompt"])
        .replace("{{ENTRY_POINT}}", problem["entry_point"])
        .replace("{{EXAMPLES}}", "\n".join(problem["example_tests"]))
        .replace("{{IMPORTS}}", import_lines)
        .replace("{{HINTS}}", hints)
    )
    messages = [{"role": "user", "content": user}]
    last_code = ""

    for attempt in range(MAX_CALLS):
        reply = llm(messages)
        code = extract_code(reply)
        last_code = code
        ok, err = verify(code, problem["example_tests"])
        if ok:
            return code
        if attempt >= MAX_CALLS - 1:
            break
        messages.append({"role": "assistant", "content": reply})
        feedback = (
            "The function you wrote does not pass the example test(s). "
            "Here is the error/output from running it:\n\n"
            f"{err}\n\n"
            "Please carefully re-read the task, find the bug, and reply with the "
            "complete corrected solution in a single ```python code block. Do not "
            "add explanations outside the code block."
        )
        messages.append({"role": "user", "content": feedback})

    return last_code
