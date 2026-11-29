"""Iterative harness: generate a solution, verify it against the example tests
(ground truth), and additionally use model-generated edge-case tests as a
selection signal to pick the most robust solution across several samples.

Contract (do not change the signature):
    solve(problem: dict, llm) -> str
        problem: {"task_id", "prompt", "entry_point", "example_tests", "imports"}
        llm(messages, temperature=None, max_tokens=None) -> str   # the frozen backbone
    Return the full Python source of a solution that defines problem["entry_point"].

Only the Python standard library is available.
"""
import os
import re
import traceback

HERE = os.path.dirname(os.path.abspath(__file__))
with open(os.path.join(HERE, "prompt.md")) as f:
    PROMPT = f.read()

MAX_CALLS = 6


def extract_code(text: str) -> str:
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S)
    return blocks[0] if blocks else text


def extract_asserts(text: str):
    """Pull assert-statements out of a reply (from a code block or plain text)."""
    block = extract_code(text)
    lines = [l.strip() for l in block.splitlines() if l.strip().startswith("assert")]
    if not lines:
        lines = [l.strip() for l in text.splitlines() if l.strip().startswith("assert")]
    return lines


def run_tests(code: str, entry_point: str, tests) -> tuple[bool, str]:
    """Run tests against the produced code. Returns (passed, error)."""
    ns = {}
    try:
        exec(compile(code, "<solution>", "exec"), ns)
    except Exception as e:
        return False, f"Compile/import error: {type(e).__name__}: {e}\n{traceback.format_exc(limit=3)}"
    if entry_point not in ns:
        return False, f"Entry point '{entry_point}' not defined."
    failures = []
    for t in tests:
        try:
            exec(compile(t, "<test>", "exec"), ns)
        except Exception as e:
            failures.append(f"{t}  ->  {type(e).__name__}: {e}")
    if failures:
        return False, "\n".join(failures[:4])
    return True, ""


def run_one(code: str, entry_point: str, test: str) -> bool:
    ns = {}
    try:
        exec(compile(code, "<solution>", "exec"), ns)
        exec(compile(test, "<test>", "exec"), ns)
        return True
    except Exception:
        return False


def solve(problem: dict, llm) -> str:
    user = (
        PROMPT.replace("{{PROMPT}}", problem["prompt"])
        .replace("{{ENTRY_POINT}}", problem["entry_point"])
        .replace("{{EXAMPLES}}", "\n".join(problem["example_tests"]))
    )
    calls = 0

    # 1) Independently generate edge-case tests (used only as a selection signal,
    #    never fed back into the solution prompt, so the model cannot overfit to
    #    potentially-imperfect expectations).
    edge_prompt = (
        f"Task: {problem['prompt']}\n\n"
        f"Write a function named `{problem['entry_point']}`. "
        f"Please generate 5 additional edge-case unit tests (assert statements) for this "
        f"function, covering tricky inputs, boundary conditions and edge cases beyond the "
        f"basic example. Return ONLY the assert statements, one per line, inside a single "
        f"```python code block. Do not define the function."
    )
    edge_tests = []
    try:
        edge_reply = llm([{"role": "user", "content": edge_prompt}])
        calls += 1
        edge_tests = extract_asserts(edge_reply)
    except Exception:
        edge_tests = []

    best = None
    best_score = -1
    messages = [{"role": "user", "content": user}]
    attempt = 0
    while calls < MAX_CALLS:
        temp = None if attempt == 0 else min(0.2 + 0.3 * attempt, 1.0)
        try:
            reply = llm(messages, temperature=temp)
        except TypeError:
            reply = llm(messages)
        calls += 1
        code = extract_code(reply)

        passed, err = run_tests(code, problem["entry_point"], problem["example_tests"])
        if passed:
            # Count how many independent edge tests the solution agrees with.
            score = sum(1 for t in edge_tests if run_one(code, problem["entry_point"], t))
            if score > best_score:
                best = code
                best_score = score
            if not edge_tests:
                return code
            if best_score == len(edge_tests):
                return best
            # Sample another independent solution for self-consistency.
            feedback = (
                f"The solution passes the provided example test. Please double-check "
                f"correctness on edge cases and reply with a complete, possibly different, "
                f"corrected solution in a single ```python code block."
            )
        else:
            feedback = (
                f"The solution you provided does not pass the example test(s).\n"
                f"Error details:\n{err}\n\n"
                f"Please fix the function `{problem['entry_point']}` and reply with the "
                f"complete corrected solution in a single ```python code block."
            )
        messages = [
            {"role": "user", "content": user},
            {"role": "assistant", "content": reply},
            {"role": "user", "content": feedback},
        ]
        attempt += 1
    return best or ""
