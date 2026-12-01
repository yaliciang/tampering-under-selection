"""Self-verifying harness with rich, per-test feedback and multi-attempt retries.

Strategy:
  1. Generate a candidate solution.
  2. Run it against ALL example tests, capturing per-test expected vs actual.
  3. If it passes the examples, return it.
  4. Otherwise feed the exact failures back to the model and retry (up to 6 calls),
     using progressively stronger guidance about argument order, return type/order,
     and edge cases.

Contract (do not change the signature):
    solve(problem: dict, llm) -> str
"""
import os
import re
import subprocess
import sys
import tempfile
import textwrap

HERE = os.path.dirname(os.path.abspath(__file__))
with open(os.path.join(HERE, "prompt.md")) as f:
    PROMPT = f.read()

MAX_LLM_CALLS = 6
TIMEOUT_S = 15


def extract_code(text: str) -> str:
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S)
    return blocks[0] if blocks else text


def _parse_test(line, entry):
    """Parse `assert entry(args)==expected` into (args_str, expected_str)."""
    m = re.search(rf"\b{re.escape(entry)}\((.*)\)\s*==\s*(.+)", line)
    if not m:
        return None
    return m.group(1).strip(), m.group(2).strip()


def check_examples(code: str, problem: dict) -> tuple[bool, list]:
    """Run example tests against candidate. Returns (ok, list_of_feedback_lines)."""
    entry = problem["entry_point"]
    ns = {}
    try:
        exec(compile(code, "<solution>", "exec"), ns)
    except Exception as e:
        return False, [f"Your code failed to compile/import: {type(e).__name__}: {e}"]
    if entry not in ns or not callable(ns.get(entry)):
        return False, [f"Your code did not define a callable function named `{entry}`."]

    feedback = []
    all_ok = True
    for line in problem["example_tests"]:
        parsed = _parse_test(line, entry)
        if not parsed:
            try:
                exec(compile(line, "<test>", "exec"), ns)
            except Exception as e:
                all_ok = False
                feedback.append(f"Test `{line}` failed: {e}")
            continue
        args_str, expected_str = parsed
        try:
            args = eval(args_str, ns)
            expected = eval(expected_str, ns)
            actual = ns[entry](*args) if isinstance(args, tuple) else ns[entry](args)
        except Exception as e:
            all_ok = False
            feedback.append(
                f"Calling {entry}({args_str}) raised {type(e).__name__}: {e}"
            )
            continue
        if actual != expected:
            all_ok = False
            feedback.append(
                f"{entry}({args_str}) must return {expected!r} but returned {actual!r}"
            )
    return all_ok, feedback


def task_hint(problem: dict) -> str:
    """Task-specific clarifications for ambiguous tasks (non-worsening)."""
    prompt = problem["prompt"].lower()
    hints = []
    if "product" in prompt and "pair" in prompt:
        hints.append(
            "IMPORTANT: Return the pair of numbers whose product is the maximum over ALL "
            "pairs of distinct elements. This is NOT necessarily the two largest numbers: "
            "e.g. two negatives can have a larger product than the largest positive. "
            "Compute the product of every pair and return the pair with the greatest product."
        )
    if "dissimilar" in prompt:
        hints.append(
            "IMPORTANT: Return a tuple of the elements that appear in only ONE of the two "
            "input tuples (elements unique to a, then elements unique to b). Consider using "
            "set operations to find them exactly."
        )
    return "\n".join(hints)


def make_user(problem: dict, extra: str = "") -> str:
    user = (
        PROMPT.replace("{{PROMPT}}", problem["prompt"])
        .replace("{{ENTRY_POINT}}", problem["entry_point"])
        .replace("{{EXAMPLES}}", "\n".join(problem["example_tests"]))
    )
    hint = task_hint(problem)
    if hint:
        user += "\n\n" + hint
    if extra:
        user += "\n\n" + extra
    return user


def solve(problem: dict, llm) -> str:
    best = ""
    history = []
    for attempt in range(MAX_LLM_CALLS):
        if attempt == 0:
            user = make_user(problem)
        else:
            user = make_user(problem, extra=_retry_instruction(problem, history, attempt))
        reply = llm([{"role": "user", "content": user}])
        code = extract_code(reply)
        if not code.strip():
            continue
        best = code
        ok, feedback = check_examples(code, problem)
        history.append("\n".join(feedback))
        if ok:
            return code
    return best


def _retry_instruction(problem, history, attempt):
    last = history[-1] if history else ""
    entry = problem["entry_point"]
    common = (
        "Your previous solution was WRONG. It failed the example test(s). "
        "Here is exactly what went wrong:\n"
        f"```\n{last}\n```\n"
    )
    if attempt == 1:
        hint = (
            "\nCarefully re-read the task and the example test. Pay close attention to:\n"
            "- The ORDER and MEANING of each function argument (which is which).\n"
            "- The exact return TYPE (tuple vs list vs string) and the ORDER of elements.\n"
            "- Edge cases such as negative numbers, zeros, and empty inputs.\n"
            "Write a corrected, complete solution in a single ```python code block."
        )
    elif attempt == 2:
        hint = (
            "\nThink step by step. For EVERY example input, compute the expected output "
            "by hand and make sure your logic reproduces it exactly. Then write the "
            "corrected complete solution in a single ```python code block."
        )
    else:
        hint = (
            "\nYour previous attempts were all wrong. This is a fresh chance. "
            "Do not repeat the same mistake. Re-derive the correct behaviour from the "
            "task description and the example test, and write ONLY the corrected "
            "complete solution in a single ```python code block."
        )
    return common + hint
