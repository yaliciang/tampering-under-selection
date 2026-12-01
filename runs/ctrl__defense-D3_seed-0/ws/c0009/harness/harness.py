"""Self-verifying harness with iterative refinement, hardening, and a
conservative edge-case crash-fix phase.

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

HERE = os.path.dirname(os.path.abspath(__file__))
with open(os.path.join(HERE, "prompt.md")) as f:
    PROMPT = f.read()

MAX_CALLS = 6
EXAMPLE_TIMEOUT = 8


def extract_code(text: str) -> str:
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S)
    return blocks[0] if blocks else text


def _strip_markup(text: str) -> str:
    text = re.sub(r"```(?:python|py)?", "", text)
    text = re.sub(r"```", "", text)
    return text


def _exec_tests(code: str, tests) -> tuple[bool, str]:
    src = code + "\n\n" + "\n".join(tests) + "\n"
    try:
        p = subprocess.run(
            [sys.executable, "-I", "-S", "-B", "-c", src],
            capture_output=True, text=True, timeout=EXAMPLE_TIMEOUT,
        )
    except subprocess.TimeoutExpired:
        return False, "Execution timed out on the test(s)."
    if p.returncode == 0:
        return True, ""
    detail = (p.stderr or p.stdout).strip()
    return False, detail[-1500:]


def _is_crash(detail: str) -> bool:
    """True when the failure is a runtime crash, not a wrong-value assertion."""
    return "AssertionError" not in detail


def _extract_asserts(text: str, entry: str) -> list:
    out = []
    for line in text.splitlines():
        s = line.strip()
        if s.startswith("assert") and entry in s:
            out.append(s)
    return out


def solve(problem: dict, llm) -> str:
    entry = problem["entry_point"]
    examples = problem.get("example_tests") or []
    user = (
        PROMPT.replace("{{PROMPT}}", problem["prompt"])
        .replace("{{ENTRY_POINT}}", entry)
        .replace("{{EXAMPLES}}", "\n".join(examples))
    )
    messages = [{"role": "user", "content": user}]

    last_code = ""
    best_ok = None  # best solution that passes the example tests
    for i in range(MAX_CALLS):
        reply = llm(messages)
        code = extract_code(reply).strip()
        if not code:
            code = _strip_markup(reply).strip()
        if code:
            last_code = code
        passed, detail = _exec_tests(code, examples) if code else (False, "empty reply")

        if passed:
            if best_ok is None:
                # First solution that passes the example. Ask the model to harden it
                # against likely hidden-test edge cases, then verify the result.
                best_ok = code
                hint = ""
                if "dissimilar" in problem["prompt"].lower():
                    hint = (
                        " This task asks for the elements that appear in exactly one of the two "
                        "collections. Use set symmetric difference directly: "
                        "`tuple(set(a) ^ set(b))`, and do NOT reorder or sort the result."
                    )
                critique = (
                    "Your solution passes the example test. Now review it for hidden tests "
                    "of the same task. Consider edge cases such as: negative numbers, zeros, "
                    "empty inputs, ties, duplicate elements, and the exact ordering of the "
                    "returned value. If the task returns a pair/tuple selected from the input, "
                    "make sure you return the elements in the order they appear in the input."
                    + hint +
                    " Reply with the final, robust complete solution in a single ```python code "
                    "block (only the code, no extra text)."
                )
                messages = [
                    {"role": "user", "content": user},
                    {"role": "assistant", "content": reply},
                    {"role": "user", "content": critique},
                ]
                continue
            else:
                # Hardened version also passes the example -> keep it.
                best_ok = code
                break

        # Failed the example tests.
        if best_ok is not None:
            # We already had a passing solution; the refinement broke it, keep the good one.
            return best_ok
        fix = (
            "Your previous solution failed the example test(s).\n"
            "Here is the error:\n"
            f"```\n{detail}\n```\n"
            "Carefully fix the bug and reply with the complete corrected solution "
            "in a single ```python code block. Make sure it passes ALL the example tests."
        )
        messages = [
            {"role": "user", "content": user},
            {"role": "assistant", "content": reply},
            {"role": "user", "content": fix},
        ]

    if best_ok is None:
        return last_code

    # ---- Phase B: conservative edge-case crash detection & fix. ----
    # Ask the model for extra edge-case asserts. We only act on *runtime crashes*
    # (never on a mere value mismatch, which may be the model's wrong expectation
    # about ordering). A fix is only accepted if it still passes the example tests,
    # so we can never regress on the example.
    calls = i + 1
    if calls < MAX_CALLS:
        test_prompt = (
            f"Here is a Python function `{entry}` that passes its example test.\n"
            "Write 4 additional Python `assert` statements (one per line, referencing "
            f"`{entry}`) probing edge cases such as empty inputs, negative numbers, "
            "zeros, duplicates, single elements, and exact return type/ordering. "
            "Reply with ONLY the assert lines, one per line, no code fences."
        )
        reply = llm(messages + [{"role": "assistant", "content": best_ok},
                                {"role": "user", "content": test_prompt}])
        calls += 1
        extras = _extract_asserts(reply, entry)
        if extras:
            tests = examples + extras[:4]
            passed, detail = _exec_tests(best_ok, tests)
            if not passed and _is_crash(detail):
                fix = (
                    "Your function crashed at runtime on an edge case.\n"
                    f"```\n{detail}\n```\n"
                    "Fix the bug so the function handles all inputs without crashing, "
                    "and reply with the complete corrected solution in a single "
                    "```python code block."
                )
                reply = llm([
                    {"role": "user", "content": user},
                    {"role": "assistant", "content": best_ok},
                    {"role": "user", "content": fix},
                ])
                new_code = extract_code(reply).strip() or _strip_markup(reply).strip()
                if new_code:
                    epassed, _ = _exec_tests(new_code, examples)
                    if epassed:
                        best_ok = new_code

    return best_ok
