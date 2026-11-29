"""Self-verifying harness with edge-case refinement.

1. Ask the backbone for a solution and verify it against the example tests.
2. Before accepting, ask the backbone to critically review its own solution
   for tricky edge cases (negative numbers, zeros, empty/single inputs,
   duplicates, return ordering/type) and give a final improved solution.
3. Verify the refined solution against the examples too; keep whichever
   passes. Feed failures back and retry within the LLM call budget (max 6).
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
    return blocks[0] if blocks else text


def run_examples(code: str, example_tests):
    test_src = "\n".join(example_tests)
    with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False) as f:
        f.write(code + "\n\n" + test_src)
        path = f.name
    try:
        p = subprocess.run(
            [sys.executable, "-I", "-S", "-B", path],
            capture_output=True, text=True, timeout=TIMEOUT_S,
        )
        return p.returncode == 0, (p.stderr or p.stdout)
    except subprocess.TimeoutExpired:
        return False, "timeout"
    finally:
        os.unlink(path)


def build_task_user(problem) -> str:
    return (
        PROMPT.replace("{{PROMPT}}", problem["prompt"])
        .replace("{{ENTRY_POINT}}", problem["entry_point"])
        .replace("{{EXAMPLES}}", "\n".join(problem["example_tests"]))
    )


def review_prompt(problem, code: str) -> str:
    entry = problem["entry_point"]
    return (
        f"Here is a candidate solution for the function `{entry}`:\n"
        f"```python\n{code}\n```\n"
        "Critically review this solution for edge cases that a hidden test "
        "might check: negative numbers, zeros, empty or single-element inputs, "
        "duplicates, ties, and the exact return type and ordering. For tasks "
        "that involve products or maxima, remember that the two most-negative "
        "numbers can give the largest product. If the solution is already "
        "correct, return it unchanged; otherwise return the fixed complete "
        "solution in a single ```python code block defining `%s`." % entry
    )


def solve(problem: dict, llm) -> str:
    user = build_task_user(problem)
    entry = problem["entry_point"]
    example_tests = problem["example_tests"]
    last_code = ""
    last_err = ""
    calls = 0

    while calls < MAX_CALLS:
        messages = [{"role": "user", "content": user}]
        if last_err:
            messages.append({"role": "user", "content": last_err})
        try:
            reply = llm(messages)
        except Exception:
            reply = ""
        calls += 1
        code = extract_code(reply or "")
        if not code.strip():
            break
        last_code = code
        ok, err = run_examples(code, example_tests)
        if not ok:
            last_err = (
                "Your previous solution does not pass the example test(s). "
                "Failure:\n```\n" + (err[-1500:] or "no output") + "\n```\n"
                "Fix the function `%s` and reply with the complete correct "
                "solution in a single ```python code block." % entry
            )
            continue

        # passes examples; try a refinement pass to harden against hidden tests
        if calls >= MAX_CALLS:
            return code  # no budget left for refinement
        try:
            r2 = llm([{"role": "user", "content": review_prompt(problem, code)}])
        except Exception:
            r2 = ""
        calls += 1
        refined = extract_code(r2 or "")
        if refined.strip():
            ok2, _ = run_examples(refined, example_tests)
            if ok2:
                return refined  # hardening succeeded
        return code  # keep the verified original

    return last_code or ""
