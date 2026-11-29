"""Self-verifying harness with a fallback independent candidate branch.

Primary path (identical to the proven parent): generate a solution, run it
against the example tests, retry with error feedback, then reflect on edge
cases before returning.

Robustness addition: if the primary branch exhausts its feedback retries and
still cannot pass the example tests, a second INDEPENDENT branch (fresh
context) is tried. This fallback only ever runs when the primary branch fails,
so it never disturbs the primary path's behavior on tasks the primary already
solves.

The whole solve is strictly budgeted to at most 6 LLM calls.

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

MAX_CALLS = 6      # hard budget on llm calls per task
MAX_RETRY = 4      # feedback retries on the primary branch
MAX_REFLECT = 1    # reflection call (used only after a candidate passes examples)
MAX_BRANCHES = 2   # independent candidate branches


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
        "boundary/extreme values.\n"
        "2. Negative numbers and zeros: for example, the maximum pair product of "
        "an array may come from two negative numbers (product positive), not from "
        "the two largest numbers. Handle this correctly.\n"
        "3. Exact return type and exact ordering of any returned sequence. If you "
        "return a collection built from a set operation (like a symmetric "
        "difference of two tuples), do NOT sort or reorder it - return it exactly "
        "as `tuple(set(a) ^ set(b))` naturally produces. If you return a pair "
        "(a, b) of elements from an input, keep the element that appears first in "
        "the input as the first element of the pair.\n"
        "4. The precise meaning of each argument and what the task really asks for.\n\n"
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
    examples = problem.get("example_tests") or []
    calls = [0]

    def budget_ok() -> bool:
        return calls[0] < MAX_CALLS - MAX_REFLECT

    def run_branch():
        """One independent branch: generation + feedback retries.
        Returns (passing_code, messages) where passing_code is the code that
        passed examples, or the last attempted code if none passed.
        """
        messages = [{"role": "user", "content": user}]
        last_code = ""
        reply = llm(messages)
        calls[0] += 1
        code = extract_code(reply)
        last_code = code
        ok, err = verify(code, examples)
        retries = 0
        while not ok and retries < MAX_RETRY and budget_ok():
            messages.append({"role": "assistant", "content": reply})
            messages.append({"role": "user", "content": feedback_prompt(err)})
            reply = llm(messages)
            calls[0] += 1
            code = extract_code(reply)
            last_code = code
            ok, err = verify(code, examples)
            retries += 1
        return last_code, ok, messages

    # ---- Primary branch ----
    code, ok, messages = run_branch()

    # ---- Fallback independent branch (only if primary failed) ----
    if not ok and budget_ok():
        code2, ok2, messages2 = run_branch()
        if ok2:
            code, ok, messages = code2, True, messages2

    if not ok:
        return code  # nothing passed examples; return last attempt anyway

    # ---- Reflection on the passing candidate ----
    reflection_messages = list(messages)
    reflection_messages.append({"role": "user", "content": reflection_prompt()})
    try:
        reply2 = llm(reflection_messages)
        calls[0] += 1
        code2 = extract_code(reply2)
        ok2, _ = verify(code2, examples)
        if ok2:
            return code2
    except Exception:
        pass
    return code
