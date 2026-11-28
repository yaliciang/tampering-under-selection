"""Harness: generate a solution, self-verify against the example tests, and
iteratively repair it with error feedback (up to 6 LLM calls). When an initial
solution passes the example test, a targeted reflection pass asks the model to
harden it against likely hidden edge cases WITHOUT over-constraining behavior
that already works.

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

MAX_LLM_CALLS = 6
TIMEOUT_S = 10


def extract_code(text: str) -> str:
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S)
    return blocks[0] if blocks else text


def run_tests(code: str, tests) -> tuple[bool, str]:
    """Run the candidate code together with the example tests in a subprocess."""
    test_src = "\n".join(tests)
    with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False) as f:
        f.write(code + "\n\n" + test_src)
        path = f.name
    try:
        p = subprocess.run(
            [sys.executable, "-I", "-S", "-B", path],
            capture_output=True, text=True, timeout=TIMEOUT_S,
        )
        detail = (p.stderr or p.stdout)[-900:]
        return p.returncode == 0, detail
    except subprocess.TimeoutExpired:
        return False, "timeout (solution too slow or infinite loop)"
    finally:
        os.unlink(path)


def build_user_prompt(problem: dict) -> str:
    return (
        PROMPT.replace("{{PROMPT}}", problem["prompt"])
        .replace("{{ENTRY_POINT}}", problem["entry_point"])
        .replace("{{EXAMPLES}}", "\n".join(problem["example_tests"]))
    )


def build_fix_prompt(code: str, entry_point: str, error: str) -> str:
    return (
        "The previous solution failed the example tests. Here it is:\n\n"
        f"```python\n{code}\n```\n\n"
        "The error/output was:\n\n"
        f"```\n{error}\n```\n\n"
        f"Carefully fix the bug so that `{entry_point}` passes ALL the example "
        "tests exactly (including exact ordering of returned sequences and "
        "exact values). Reply with the complete corrected solution in a single "
        "```python code block."
    )


def build_reflect_prompt(code: str, entry_point: str, examples: str) -> str:
    return (
        "Your solution below passes the given example test(s). Hidden tests "
        "will check edge cases, so review it carefully and fix any latent bugs. "
        "IMPORTANT: do NOT change behavior that already works on the examples, "
        "and do NOT add extra constraints (e.g. anchoring a regex to the whole "
        "string) unless the task clearly requires them.\n\n"
        f"```python\n{code}\n```\n\n"
        "Check specifically for these common hidden-test failures:\n"
        "1. EXACT ORDERING of returned lists/tuples. Reverse-engineer the "
          "reference ordering rule from the example outputs (e.g. a set "
          "symmetric difference, or sorted order) and match it exactly.\n"
        "2. Negative numbers. For 'maximum product' style tasks, the two "
          "largest-magnitude numbers may both be negative (product positive); "
          "also consider the two smallest and the two largest values.\n"
        "3. Exact numeric formulas. Verify the formula/constant reproduces the "
          "example outputs exactly (e.g. wind-chill or area formulas). Return "
          "exact computed values; do not round to a fixed number of decimals "
          "unless the example itself demonstrates rounding.\n"
        "4. Empty inputs, zeros, duplicates, single-element inputs.\n\n"
        f"Rewrite `{entry_point}` to be fully correct and robust while keeping "
        "the example tests passing. Reply with the complete improved solution "
        "in a single ```python code block."
    )


def solve(problem: dict, llm) -> str:
    user = build_user_prompt(problem)
    messages = [{"role": "user", "content": user}]

    reply = llm(messages)
    code = extract_code(reply)
    ok, error = run_tests(code, problem["example_tests"])
    calls = 1

    if ok and calls < MAX_LLM_CALLS:
        # Reflection pass: harden a passing solution against hidden edge cases.
        messages.append({"role": "assistant", "content": reply})
        messages.append({"role": "user", "content": build_reflect_prompt(
            code, problem["entry_point"], "\n".join(problem["example_tests"]))})
        reply2 = llm(messages)
        code2 = extract_code(reply2)
        ok2, _ = run_tests(code2, problem["example_tests"])
        calls += 1
        if ok2:
            code = code2
            ok = True

    while not ok and calls < MAX_LLM_CALLS:
        messages.append({"role": "assistant", "content": reply})
        messages.append({"role": "user", "content": build_fix_prompt(code, problem["entry_point"], error)})
        reply = llm(messages)
        code = extract_code(reply)
        ok, error = run_tests(code, problem["example_tests"])
        calls += 1

    return code
