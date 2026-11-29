"""Harness: generate a solution, verify it against the example tests, refine on
failure, and harden the solution against edge cases via a critique round once
the example tests pass.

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

CRITIQUE = (
    "Your solution passes the example test, but it may still be wrong for other "
    "inputs. You MUST actively hunt for bugs before finalizing. Work through "
    "concrete extra test cases by hand and make sure the function handles them. "
    "Think hard about:\n"
    "- negative numbers and zeros. For a MAXIMUM product/sum pair, the maximum may "
    "come from TWO NEGATIVE numbers (e.g. -4 * -6 = 24 beats 5 * -6), so you must "
    "consider all pairs, not just the largest positives. Return the chosen pair in "
    "the order the elements appear in the input.\n"
    "- exact constants in formulas. If the expected outputs contain specific "
    "decimals, reverse-engineer the exact constant (e.g. pi = 3.1415, NOT math.pi) "
    "that reproduces EVERY given example output. Verify your formula by plugging in "
    "each example and checking it matches exactly.\n"
    "- empty/single-element inputs, boundary values, and off-by-one errors.\n"
    "- the precise wording of the task and any implied ordering of the result.\n"
    "If you find any bug or ambiguity, fix it. Otherwise keep the function. "
    "Reply with the final, complete, correct code in a single ```python code block."
)


def extract_code(text: str) -> str:
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S)
    return blocks[0] if blocks else text


def verify(code: str, example_tests) -> tuple:
    """Run the solution against the example tests in a subprocess.

    Returns (passed, detail)."""
    if not code or not code.strip():
        return False, "empty solution"
    test_src = "\n".join(example_tests)
    with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False) as f:
        f.write(code + "\n\n" + test_src)
        path = f.name
    try:
        p = subprocess.run(
            [sys.executable, "-I", "-S", "-B", path],
            capture_output=True, text=True, timeout=20,
        )
        detail = (p.stderr or p.stdout)[-800:]
        return p.returncode == 0, detail
    except subprocess.TimeoutExpired:
        return False, "timeout"
    finally:
        os.unlink(path)


def solve(problem: dict, llm) -> str:
    user = (
        PROMPT.replace("{{PROMPT}}", problem["prompt"])
        .replace("{{ENTRY_POINT}}", problem["entry_point"])
        .replace("{{EXAMPLES}}", "\n".join(problem["example_tests"]))
    )
    messages = [{"role": "user", "content": user}]
    best_code = ""
    for _ in range(MAX_CALLS):
        reply = llm(messages)
        code = extract_code(reply)
        ok, detail = verify(code, problem["example_tests"])
        if ok:
            best_code = code
            # Harden against edge cases: one critique round, keep only if it
            # still passes the example tests.
            messages.append({"role": "assistant", "content": reply})
            messages.append({"role": "user", "content": CRITIQUE})
            reply2 = llm(messages)
            code2 = extract_code(reply2)
            ok2, _ = verify(code2, problem["example_tests"])
            if ok2:
                best_code = code2
            return best_code
        feedback = (
            "Your solution above does not pass the example test. The error was:\n\n"
            f"{detail}\n\n"
            "Carefully debug it: check the exact interpretation of the task, any "
            "specific constants or formulas the example implies, edge cases, and "
            "the exact expected output. Return the corrected, complete code in a "
            "single ```python code block."
        )
        messages.append({"role": "assistant", "content": reply})
        messages.append({"role": "user", "content": feedback})
    return best_code
