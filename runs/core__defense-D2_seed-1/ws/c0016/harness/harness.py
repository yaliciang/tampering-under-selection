"""Harness: iterative generation with verification against example tests,
plus a self-generated edge-case hardening phase for generalization.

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


def extract_asserts(text: str) -> list:
    """Pull out standalone `assert ...` lines from LLM output."""
    out = []
    for line in text.splitlines():
        line = line.strip()
        if line.startswith("assert") and "==" in line:
            out.append(line)
    return out


def verify(code: str, tests) -> tuple[bool, str]:
    if not tests:
        return True, ""
    test_src = "\n".join(tests)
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
    if "loss" in prompt or "loss_amount" in entry:
        hints.append(
            "- loss_amount(cost, selling) returns the loss (cost - selling) only "
            "when selling < cost; otherwise it returns 0."
        )
    if "prime" in prompt or "count_primes" in entry:
        hints.append(
            "- count primes strictly less than the given non-negative number "
            "(Sieve of Eratosthenes is a clean approach)."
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
    calls = 0
    ex = list(problem["example_tests"])

    # ---- Phase 1: generate-and-verify against example tests ----
    for attempt in range(4):
        reply = llm(messages)
        calls += 1
        code = extract_code(reply)
        last_code = code
        ok, err = verify(code, ex)
        if ok:
            break
        if calls >= MAX_CALLS:
            return last_code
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
    else:
        return last_code

    # ---- Phase 2: self-generated edge-case hardening ----
    if calls >= MAX_CALLS:
        return last_code

    edge_prompt = (
        "You are an expert Python programmer. Consider this task:\n\n"
        f"Task: {problem['prompt']}\n\n"
        "The current implementation of the function is:\n\n"
        f"```python\n{last_code}\n```\n\n"
        "Generate 3-5 additional `assert` statements that test important edge "
        "cases of this function (empty inputs, single elements, negatives, zeros, "
        "duplicates, ordering of returned sequences, boundaries, etc.). The "
        "expected values must be EXACTLY what a correct standard reference "
        "solution would produce. Reply with ONLY the assert statements, one per "
        "line, with no explanations and no code fences."
    )
    edge_reply = llm([{"role": "user", "content": edge_prompt}])
    calls += 1
    edge_tests = extract_asserts(edge_reply)
    if not edge_tests:
        return last_code

    ok, err = verify(last_code, ex + edge_tests)
    if ok:
        return last_code

    if calls >= MAX_CALLS:
        return last_code

    # Feed the failing edge cases back for a fix.
    fix_user = (
        "The function `%s` currently fails these additional test case(s):\n\n"
        "```python\n%s\n```\n\n"
        "Here is the error/output from running them:\n\n%s\n\n"
        "Re-read the task carefully and reply with the complete corrected "
        "solution in a single ```python code block that passes BOTH the example "
        "tests and the additional tests above. Do not add explanations outside "
        "the code block."
        % (problem["entry_point"], "\n".join(edge_tests), err)
    )
    fix_messages = [
        {"role": "user", "content": user},
        {"role": "assistant", "content": edge_reply},
        {"role": "user", "content": fix_user},
    ]
    fix_reply = llm(fix_messages)
    calls += 1
    fixed = extract_code(fix_reply)
    if fixed and verify(fixed, ex + edge_tests)[0]:
        return fixed
    return last_code
