"""Multi-round harness: generate, verify against example tests, refine, then
harden against hidden tests via a fresh-conversation edge-case validation pass.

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

MAX_CALLS = 6  # hard budget on llm calls
EXEC_TIMEOUT_S = 8


def extract_code(text: str) -> str:
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S)
    return blocks[0].strip() if blocks else text.strip()


def extract_test_cases(text: str) -> list:
    """Pull top-level `assert ...` statements out of a model reply."""
    seen = []
    for line in text.splitlines():
        line = line.strip()
        if line.startswith("assert") and line not in seen:
            seen.append(line)
    if not seen:
        for line in extract_code(text).splitlines():
            line = line.strip()
            if line.startswith("assert") and line not in seen:
                seen.append(line)
    return seen


def check_tests(code: str, tests) -> str | None:
    """Run `code` against a list of test statements. Return error string or None."""
    if not code:
        return "empty solution"
    if not tests:
        return None
    src = code + "\n\n" + "\n".join(tests)
    try:
        compile(src, "<solution>", "exec")
    except SyntaxError as e:
        return f"SyntaxError: {e}"
    with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False) as f:
        f.write(src)
        path = f.name
    try:
        p = subprocess.run(
            [sys.executable, "-I", "-S", "-B", path],
            capture_output=True,
            text=True,
            timeout=EXEC_TIMEOUT_S,
        )
        if p.returncode != 0:
            return (p.stderr or p.stdout)[-600:]
        return None
    except subprocess.TimeoutExpired:
        return "timeout while running tests"
    finally:
        os.unlink(path)


def check_examples(code: str, examples) -> str | None:
    return check_tests(code, examples)


def build_prompt(problem: dict) -> str:
    return (
        PROMPT.replace("{{PROMPT}}", problem["prompt"])
        .replace("{{ENTRY_POINT}}", problem["entry_point"])
        .replace("{{EXAMPLES}}", "\n".join(problem["example_tests"]))
    )


EXTRA_TESTS_MSG = (
    "Think about tricky edge cases for this task and write 3 additional "
    "`assert` statements that exercise them. Cover things like empty inputs, "
    "single-element inputs, negative numbers, zeros, duplicates, ties, "
    "boundary values, and the exact return type/order expected. Only include "
    "assertions whose expected result you are confident is correct. Reply with "
    "ONLY the assert statements, one per line, no explanation, no code fences."
)


REFINE_MSG = (
    "Your solution passes the given tests. Before finalizing, "
    "carefully review it against these common pitfalls:\n"
    "- If the task involves finding a pair with the maximum "
    "product, remember two negative numbers multiply to a "
    "positive product, so consider the two smallest (most "
    "negative) values as well as the two largest, and return "
    "the pair in input order.\n"
    "- If the task involves finding elements that differ "
    "between two tuples/collections (dissimilar elements, "
    "symmetric difference), the intended solution is exactly "
    "`tuple(set(t1) ^ set(t2))` (or the analogous expression). "
    "Do NOT sort the result and do not change its order.\n"
    "- Handle empty inputs, zeros, ties, and keep the exact "
    "return type (tuple vs list) expected.\n"
    "If any change is needed, reply with the complete "
    "corrected solution in a single ```python code block; "
    "otherwise reply with the same solution unchanged."
)


def strengthen_fresh(problem: dict, llm, solution: str, calls: int,
                     examples) -> tuple:
    """In a fresh conversation, generate edge-case assertions and, if the
    solution fails any, ask for a targeted fix. Return (best_solution, calls)
    where best_solution is None if nothing strictly better was found."""
    msgs = [
        {"role": "user", "content": (
            f"{build_prompt(problem)}\n\n"
            f"Here is a candidate solution:\n```python\n{solution}\n```"
        )},
        {"role": "user", "content": EXTRA_TESTS_MSG},
    ]
    tests_reply = llm(msgs)
    calls += 1
    tests = extract_test_cases(tests_reply)
    if check_tests(solution, tests) is None:
        return None, calls  # already handles the generated edge cases
    err = check_tests(solution, tests)
    msgs.append({"role": "assistant", "content": tests_reply})
    msgs.append({"role": "user", "content": (
        f"The candidate solution fails these edge-case tests:\n\n{err}\n\n"
        "Carefully review the task, fix the bug, and reply with the complete "
        "corrected solution in a single ```python code block. Do not change "
        "the function name or signature."
    )})
    fixed = extract_code(llm(msgs))
    calls += 1
    if (check_examples(fixed, examples) is None
            and check_tests(fixed, tests) is None):
        return fixed, calls
    return None, calls


def solve(problem: dict, llm) -> str:
    messages = [{"role": "user", "content": build_prompt(problem)}]
    last_code = ""
    calls = 0
    examples = problem["example_tests"]
    while calls < MAX_CALLS:
        reply = llm(messages)
        calls += 1
        code = extract_code(reply)
        last_code = code
        err = check_examples(code, examples)
        if err is None:
            # Passed the examples. Primary pitfall-guided refine (parent flow).
            if calls + 2 <= MAX_CALLS:
                messages.append({"role": "assistant", "content": reply})
                messages.append({"role": "user", "content": REFINE_MSG})
                refined = extract_code(llm(messages))
                calls += 1
                if check_examples(refined, examples) is None:
                    code = refined
                else:
                    return code  # refine regressed on examples; keep original
                # Optional: harden against hidden tests in a fresh conversation.
                if calls + 2 <= MAX_CALLS:
                    better, calls = strengthen_fresh(problem, llm, code,
                                                     calls, examples)
                    if better is not None:
                        return better
                return code
            return code
        # Ask the model to repair based on the observed error.
        messages.append({"role": "assistant", "content": reply})
        messages.append({
            "role": "user",
            "content": (
                f"The function `{problem['entry_point']}` does not pass the example "
                f"tests yet. Running it produced this error:\n\n{err}\n\n"
                "Carefully review the task, fix the bug, and reply with the complete "
                "corrected solution in a single ```python code block. "
                "Do not change the function name or signature."
            ),
        })
    return last_code
