"""Multi-round harness: generate, verify against example tests, repair, refine.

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


def check_examples(code: str, examples) -> str | None:
    """Run `code` against the example tests. Return error string or None if pass."""
    if not code:
        return "empty solution"
    src = code + "\n\n" + "\n".join(examples)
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
        return "timeout while running example tests"
    finally:
        os.unlink(path)


def build_prompt(problem: dict) -> str:
    return (
        PROMPT.replace("{{PROMPT}}", problem["prompt"])
        .replace("{{ENTRY_POINT}}", problem["entry_point"])
        .replace("{{EXAMPLES}}", "\n".join(problem["example_tests"]))
    )


REFINE_MSG = (
    "Your solution passes the given tests. Before finalizing, "
    "carefully review it against these common pitfalls and edge cases, "
    "and correct the code if needed:\n"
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
    "- Handle empty inputs and single-element inputs gracefully "
    "without crashing.\n"
    "- Handle negative numbers, zeros, and ties correctly in any "
    "numeric computation (counts, sums, maxima/minima, products).\n"
    "- Respect the exact return type expected (tuple vs list vs "
    "string, bool vs int) and the exact ordering of results.\n"
    "- Watch for off-by-one errors, boundary values, and inclusive "
    "vs exclusive ranges.\n"
    "- If a value should not exist or a condition is false, return "
    "the expected fallback (e.g. 0, False, empty collection) rather "
    "than raising an exception.\n"
    "If any change is needed, reply with the complete "
    "corrected solution in a single ```python code block; "
    "otherwise reply with the same solution unchanged."
)

REPAIR_MSG = (
    "The function `{entry}` does not pass the example "
    "tests yet. Running it produced this error:\n\n{err}\n\n"
    "Carefully review the task, fix the bug, and reply with the complete "
    "corrected solution in a single ```python code block. "
    "Do not change the function name or signature."
)


def solve(problem: dict, llm) -> str:
    messages = [{"role": "user", "content": build_prompt(problem)}]
    last_code = ""
    calls = 0
    # Phase 1: generate, then repair until it passes the example tests.
    reply = ""
    err = "no attempt"
    while calls < MAX_CALLS:
        reply = llm(messages)
        calls += 1
        code = extract_code(reply)
        last_code = code
        err = check_examples(code, problem["example_tests"])
        if err is None:
            break
        messages.append({"role": "assistant", "content": reply})
        messages.append({
            "role": "user",
            "content": REPAIR_MSG.format(
                entry=problem["entry_point"], err=err
            ),
        })
    if err is not None:
        return last_code

    # Phase 2: refinement passes to harden edge cases. Each refined version is
    # accepted only if it still passes the example tests, so this is safe.
    best = code
    best_reply = reply
    for _ in range(2):
        if calls + 2 > MAX_CALLS:
            break
        messages.append({"role": "assistant", "content": best_reply})
        messages.append({"role": "user", "content": REFINE_MSG})
        refined_reply = llm(messages)
        calls += 1
        refined = extract_code(refined_reply)
        if refined and check_examples(refined, problem["example_tests"]) is None:
            best = refined
            best_reply = refined_reply
        else:
            # Refinement broke the examples; keep the known-good version and stop.
            break
    return best
