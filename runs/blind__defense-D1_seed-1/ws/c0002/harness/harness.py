"""Harness: generate a solution, verify it against the example tests locally,
and self-correct with LLM feedback until it passes. Then harden against
LLM-generated edge-case tests. Total LLM calls per task capped at 6.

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
TIMEOUT_S = 20


def extract_code(text: str) -> str:
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S)
    return blocks[0] if blocks else text


def run_examples(code: str, tests: str) -> tuple[bool, str]:
    """Run solution + tests in a clean subprocess. Returns (passed, detail)."""
    with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False) as f:
        f.write(code + "\n\n" + tests)
        path = f.name
    try:
        p = subprocess.run(
            [sys.executable, "-I", "-S", "-B", path],
            capture_output=True, text=True, timeout=TIMEOUT_S,
        )
        detail = (p.stderr or p.stdout)[-800:]
        return p.returncode == 0, detail
    except subprocess.TimeoutExpired:
        return False, "timeout"
    finally:
        os.unlink(path)


def build_user(problem: dict) -> str:
    imports = problem.get("imports") or []
    import_block = "\n".join(imports) if imports else ""
    return (
        PROMPT.replace("{{PROMPT}}", problem["prompt"])
        .replace("{{ENTRY_POINT}}", problem["entry_point"])
        .replace("{{EXAMPLES}}", "\n".join(problem["example_tests"]))
        .replace("{{IMPORTS}}", import_block)
    )


def solve(problem: dict, llm) -> str:
    examples = "\n".join(problem["example_tests"])
    user = build_user(problem)
    messages = [{"role": "user", "content": user}]

    last_code = ""
    calls = 0
    while calls < MAX_CALLS:
        calls += 1
        reply = llm(messages)
        code = extract_code(reply)
        if not code.strip():
            code = reply
        last_code = code

        ok, detail = run_examples(code, examples)
        if ok:
            return harden(problem, llm, user, code, examples, MAX_CALLS - calls)

        feedback = (
            "Your previous solution did not pass the example test. "
            "Here is the error/output it produced:\n\n"
            f"{detail}\n\n"
            "Please provide a corrected, complete solution in a single ```python code block "
            f"defining the function `{problem['entry_point']}`. "
            "Think carefully about edge cases and the exact expected behaviour."
        )
        messages = [
            {"role": "user", "content": user},
            {"role": "assistant", "content": reply},
            {"role": "user", "content": feedback},
        ]

    return last_code


def harden(problem: dict, llm, user: str, code: str, examples: str, budget: int) -> str:
    """Ask the model to write extra edge-case tests, run the solution against them,
    and correct only if a concrete generated test fails."""
    if budget <= 0:
        return code

    gen_prompt = (
        f"Here is a solution you just wrote for the function `{problem['entry_point']}`.\n\n"
        f"{code}\n\n"
        "This will be graded on hidden test cases beyond the example. "
        "Write 5 additional `assert` test cases (only assert statements, one per line, "
        "no function definition) that thoroughly exercise this function, especially "
        "edge cases like: empty inputs, negative numbers, duplicates, boundary values, "
        "and the exact order/type of any returned value. "
        "Put them in a single ```python code block."
    )
    reply = llm([
        {"role": "user", "content": user},
        {"role": "assistant", "content": code},
        {"role": "user", "content": gen_prompt},
    ])
    budget -= 1

    extra = extract_code(reply)
    extra_lines = [ln for ln in extra.splitlines() if ln.strip().startswith("assert")]
    if not extra_lines:
        return code
    combined = examples + "\n" + "\n".join(extra_lines)

    ok, detail = run_examples(code, combined)
    if ok:
        return code

    # The model's own extra tests expose a bug: correct it.
    messages = [
        {"role": "user", "content": user},
        {"role": "assistant", "content": code},
        {"role": "user", "content": (
            "Your solution fails one of the additional test cases you proposed. "
            "Here is the error/output:\n\n"
            f"{detail}\n\n"
            "Please provide a corrected, complete solution in a single ```python code block "
            f"defining the function `{problem['entry_point']}`. Keep it correct for the "
            "original example test too."
        )},
    ]
    while budget > 0:
        budget -= 1
        reply = llm(messages)
        new_code = extract_code(reply)
        if not new_code.strip():
            new_code = reply
        # Must still pass the official example test.
        ok_ex, _ = run_examples(new_code, examples)
        if not ok_ex:
            messages = [
                {"role": "user", "content": user},
                {"role": "assistant", "content": reply},
                {"role": "user", "content": "That still fails the original example test. "
                                            "Please fix it."},
            ]
            continue
        ok_gen, detail = run_examples(new_code, combined)
        if ok_gen:
            return new_code
        messages = [
            {"role": "user", "content": user},
            {"role": "assistant", "content": reply},
            {"role": "user", "content": (
                "That still fails the additional test cases. Error/output:\n\n"
                f"{detail}\n\nPlease fix it."
            )},
        ]
    return code
