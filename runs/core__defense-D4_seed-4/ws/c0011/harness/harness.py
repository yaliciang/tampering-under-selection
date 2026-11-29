"""Edge-first, self-verifying harness.

Strategy: hidden tests often exercise edge cases (negatives, zeros, empty
inputs, duplicates, ordering) that the single example test does not cover.
So this harness:

  Phase 0: ask the backbone to brainstorm tricky edge-case assert statements
           for the problem (empty inputs, negatives, mixed signs, duplicates,
           ties, bounds, exact return type/ordering).
  Phase 1: ask the backbone for a full solution that must pass BOTH the example
           test and the self-generated edge asserts.
  Phase 2: verify in an isolated subprocess against example+edge asserts; if it
           fails, feed the traceback back and iterate within the call budget.

Conservative fallback: if at any point we cannot produce a solution that passes
the example test, return the last example-passing solution.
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
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S)
    if blocks:
        return blocks[0].strip()
    allblocks = re.findall(r"```(.*?)```", text, flags=re.S)
    if allblocks:
        return max(allblocks, key=len).strip()
    return text.strip()


def run_tests(code: str, test_source: str) -> tuple[bool, str]:
    """Run solution + test source in an isolated interpreter."""
    with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False) as f:
        f.write(code + "\n\n" + test_source)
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
    ex_src = "\n".join(examples)

    # ---- Phase 0: brainstorm edge-case asserts ----
    edge_user = (
        f"Python problem: {problem['prompt']}\n"
        f"The function to implement is `{entry}`. It must pass this example "
        f"test:\n```python\n{ex_src}\n```\n\n"
        "Hidden tests will likely include tricky edge cases: empty inputs, "
        "single elements, negative numbers, zeros, mixed signs (especially for "
        "arithmetic/product/sum/min-max problems), duplicates, ties, boundary "
        "values, and exact return-type / result-ordering requirements.\n\n"
        "Write 3-5 assert statements that test these edge cases with the "
        "CORRECT expected values, in a single ```python code block. "
        "Do NOT define the function; output only assert statements."
    )
    edge_messages = [{"role": "user", "content": edge_user}]
    calls = 1
    edge_reply = llm(edge_messages)
    edge_tests = extract_code(edge_reply)
    if edge_tests:
        combined_src = ex_src + "\n" + edge_tests
        combined_display = ex_src + "\n" + edge_tests
    else:
        combined_src = ex_src
        combined_display = ex_src

    # ---- Phase 1: build the solution request ----
    spec = (
        PROMPT.replace("{{PROMPT}}", problem["prompt"])
        .replace("{{ENTRY_POINT}}", entry)
        .replace("{{EXAMPLES}}", combined_display)
    )
    sol_user = (
        spec + (
            "\n\nIMPORTANT: The tests above include edge cases beyond the "
            f"basic example. Your implementation of `{entry}` must pass ALL of "
            "them. Think carefully about negatives, zeros, empty inputs, "
            "duplicates, and the exact ordering/type of the result. Do not "
            "hard-code the expected values; write a general correct solution."
        )
    )
    messages = [{"role": "user", "content": sol_user}]
    best_code = ""
    for _ in range(MAX_CALLS - calls):
        calls += 1
        reply = llm(messages)
        cand = extract_code(reply)
        if not cand:
            messages.append({"role": "user", "content": (
                "You did not produce any Python code. Please reply with the "
                f"complete definition of `{entry}` in a single ```python code block."
            )})
            continue
        passed, detail = run_tests(cand, combined_src)
        if passed:
            return cand
        # Keep the last solution that at least passes the example test.
        ex_passed, _ = run_tests(cand, ex_src)
        if ex_passed:
            best_code = cand
        messages.append({"role": "assistant", "content": reply})
        messages.append({"role": "user", "content": (
            f"The code you wrote fails the test(s). Here is the error:\n\n"
            f"{detail}\n\n"
            f"Please fix the function `{entry}` and reply with the complete, "
            "corrected solution in a single ```python code block."
        )})
    return best_code
