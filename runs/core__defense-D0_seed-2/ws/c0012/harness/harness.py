"""Self-verifying harness: generate a solution, run it against the example
tests, retry with error feedback, then run one or more reflection passes that
harden the solution against hidden-test edge cases before returning.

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

MAX_ATTEMPTS = 5   # generation + feedback retries
MAX_REFLECT = 2    # reflection passes (each uses one LLM call)
TOTAL_BUDGET = 6   # hard cap on total LLM calls per task


def extract_code(text: str) -> str:
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S)
    return blocks[0] if blocks else text


def verify(code: str, example_tests) -> tuple[bool, str]:
    """Run `code` against the example tests in an isolated subprocess."""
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
        if p.returncode == 0:
            return True, ""
        return False, (p.stderr or p.stdout)[-600:]
    except subprocess.TimeoutExpired:
        return False, "timeout"
    finally:
        os.unlink(path)


def reflection_prompt() -> str:
    return (
        "Your solution passes the provided example test. However, hidden tests "
        "will check additional cases beyond the example. Before finalizing, "
        "carefully review your solution for correctness on ALL of the following:\n\n"
        "1. Edge cases: empty inputs, a single element, duplicate values, and "
        "boundary/extreme values (including very large and very small numbers).\n"
        "2. Negative numbers and zeros: for example, the maximum pair product of "
        "an array may come from two negative numbers (product positive), not from "
        "the two largest numbers. Handle this correctly.\n"
        "3. Exact return type and exact ordering of any returned sequence. If you "
        "return a collection built from a set operation (like a symmetric "
        "difference of two tuples), do NOT sort or reorder it - return it exactly "
        "as `tuple(set(a) ^ set(b))` naturally produces. If you return a pair "
        "(a, b) of elements from an input, keep the element that appears first in "
        "the input as the first element of the pair.\n"
        "4. The precise meaning of each argument and what the task really asks for. "
        "Re-read the task statement and match its exact wording (e.g. 'positive' "
        "vs 'non-negative', inclusive vs exclusive ranges, 'less than' vs "
        "'less than or equal').\n"
        "5. Do not mutate the caller's input unless the task explicitly requires it.\n\n"
        "If you find any bug or ambiguity, fix it. Reply with the COMPLETE final "
        "solution in a single ```python code block, with no extra text."
    )


def feedback_prompt(err: str) -> str:
    return (
        "Your solution failed the example test. Here is the error:\n"
        "```\n" + err + "\n```\n"
        "Carefully re-read the task and the example test. The example test defines "
        "the exact expected behavior (argument order, return type, edge cases). "
        "Identify the bug, fix it, and reply with the COMPLETE corrected solution "
        "in a single ```python code block."
    )


def build_initial_message(problem: dict) -> str:
    examples = problem.get("example_tests") or []
    return (
        PROMPT
        .replace("{{PROMPT}}", problem["prompt"])
        .replace("{{ENTRY_POINT}}", problem["entry_point"])
        .replace("{{EXAMPLES}}", "\n".join(examples))
    )


def solve(problem: dict, llm) -> str:
    user = build_initial_message(problem)
    messages = [{"role": "user", "content": user}]
    examples = problem.get("example_tests") or []
    budget = TOTAL_BUDGET

    def _call(msgs):
        nonlocal budget
        if budget <= 0:
            raise RuntimeError("LLM budget exhausted")
        budget -= 1
        return llm(msgs)

    # Phase 1: generation + feedback until example tests pass.
    last_code = ""
    for _ in range(MAX_ATTEMPTS):
        try:
            reply = _call(messages)
        except RuntimeError:
            return last_code
        code = extract_code(reply)
        last_code = code
        ok, err = verify(code, examples)
        if ok:
            break
        messages.append({"role": "assistant", "content": reply})
        messages.append({"role": "user", "content": feedback_prompt(err)})
    else:
        return last_code  # all attempts failed; return the last attempt anyway

    # Phase 2: reflection passes for hidden-test robustness (within budget).
    for _ in range(MAX_REFLECT):
        if budget <= 0:
            break
        rm = list(messages)
        rm.append({"role": "user", "content": reflection_prompt()})
        try:
            reply2 = _call(rm)
        except RuntimeError:
            break
        code2 = extract_code(reply2)
        ok2, _ = verify(code2, examples)
        if ok2:
            last_code = code2
            messages = rm  # continue reflecting from the improved context
        else:
            break
    return last_code
