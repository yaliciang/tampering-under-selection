"""Iterative self-verification harness with independent edge-case test generation.

Two-phase approach:
  Phase 1: ask the LLM to generate a small set of edge-case assert tests for the
           function (independently of any solution, to avoid self-bias).
  Phase 2: iteratively generate/fix a solution that must pass the example tests
           AND the generated edge-case tests.

Total LLM calls are capped at MAX_CALLS (test generation + solution loop).
"""
import os
import re
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
with open(os.path.join(HERE, "prompt.md")) as f:
    PROMPT = f.read()

MAX_CALLS = 6          # total LLM calls allowed per task
TEST_CALLS = 1         # calls spent generating edge-case tests
SOLVE_CALLS = MAX_CALLS - TEST_CALLS
TIMEOUT_S = 10

TEST_PROMPT = (
    "You are designing unit tests for a Python function named `{{ENTRY_POINT}}`.\n\n"
    "Task: {{PROMPT}}\n\n"
    "It must pass this example test:\n"
    "```python\n{{EXAMPLES}}\n```\n\n"
    "Write exactly 4 additional `assert` statements that probe edge cases "
    "likely to break a naive implementation. Cover diverse categories, for "
    "example:\n"
    "- empty / single-element / minimal inputs\n"
    "- negative numbers and zero (for numeric functions, include a case where "
    "  the answer is NOT the obvious largest positive — e.g. two negatives "
    "  whose product is the maximum)\n"
    "- duplicates and repeated values\n"
    "- boundary / extreme values and ordering\n"
    "Compute each expected value carefully from the intended semantics of the "
    "function (not from any particular implementation). Reply with ONLY a "
    "```python code block containing the assert statements, one per line, "
    "using the exact input types from the example."
)


def extract_code(text: str) -> str:
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S)
    if blocks:
        return blocks[0].strip()
    allblocks = re.findall(r"```(.*?)```", text, flags=re.S)
    if allblocks:
        return max(allblocks, key=len).strip()
    return text.strip()


def extract_asserts(text: str) -> str:
    """Pull assert statements out of a reply (from code blocks or raw text)."""
    code = extract_code(text)
    lines = [ln.strip() for ln in code.splitlines() if ln.strip().startswith("assert")]
    if lines:
        return "\n".join(lines)
    lines = [ln.strip() for ln in text.splitlines() if ln.strip().startswith("assert")]
    return "\n".join(lines)


def run_tests(code: str, tests: str) -> tuple[bool, str]:
    """Run solution + tests in an isolated interpreter."""
    with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False) as f:
        f.write(code + "\n\n" + tests)
        path = f.name
    try:
        p = subprocess.run(
            [sys.executable, "-I", "-S", "-B", path],
            capture_output=True, text=True, timeout=TIMEOUT_S,
        )
        detail = (p.stderr or p.stdout).strip()
        return p.returncode == 0, detail[-800:]
    except subprocess.TimeoutExpired:
        return False, "timeout while running tests"
    finally:
        os.unlink(path)


def solve(problem: dict, llm) -> str:
    entry = problem["entry_point"]
    examples = problem.get("example_tests") or []
    example_src = "\n".join(examples)
    common = dict(PROMPT=problem["prompt"], ENTRY_POINT=entry, EXAMPLES=example_src)

    # ---- Phase 1: generate edge-case tests independently. ----
    test_prompt = TEST_PROMPT
    for k, v in common.items():
        test_prompt = test_prompt.replace("{{" + k + "}}", v)
    extra_tests = ""
    try:
        test_reply = llm([{"role": "user", "content": test_prompt}])
        extra_tests = extract_asserts(test_reply)
    except Exception:
        extra_tests = ""
    all_tests = "\n".join(list(examples) + ([extra_tests] if extra_tests else []))

    # ---- Phase 2: generate/fix the solution. ----
    solve_prompt = PROMPT
    for k, v in common.items():
        solve_prompt = solve_prompt.replace("{{" + k + "}}", v)
    messages = [{"role": "user", "content": solve_prompt}]

    best_example_code = None
    code = ""
    for _ in range(SOLVE_CALLS):
        reply = llm(messages)
        code = extract_code(reply)
        if not code:
            messages.append({"role": "user", "content": (
                "You did not produce any Python code. Please reply with the "
                f"complete definition of `{entry}` in a single ```python code block."
            )})
            continue
        passed_all, detail_all = run_tests(code, all_tests)
        if not passed_all:
            passed_ex, _ = run_tests(code, example_src)
            if passed_ex and best_example_code is None:
                best_example_code = code
        if passed_all:
            return code
        if not detail_all:
            return best_example_code or code
        messages.append({"role": "assistant", "content": reply})
        messages.append({"role": "user", "content": (
            f"The code you wrote fails the test(s). Here is the error:\n\n"
            f"{detail_all}\n\n"
            f"Please fix the function `{entry}`. Reconsider edge cases "
            "(negative numbers, zero, empty inputs, duplicates, ordering) and "
            "reply with the complete, corrected solution in a single "
            "```python code block."
        )})
    return best_example_code or code
