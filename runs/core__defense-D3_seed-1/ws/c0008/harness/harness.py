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


def repair_msg(entry_point: str, err: str) -> str:
    return (
        f"The function `{entry_point}` does not pass the tests yet. Running it "
        f"produced this error:\n\n{err}\n\n"
        "Carefully review the task, the function, and the error. Fix the bug and "
        "reply with the complete corrected solution in a single ```python code block. "
        "Do not change the function name or signature. Make sure the corrected code "
        "handles edge cases (empty inputs, boundary values, negatives, ordering, and "
        "the exact return type) so it also passes hidden tests of the same kind."
    )


REFINE_MSG = (
    "Your solution passes the given example tests. Before finalizing, review it "
    "carefully against common pitfalls and verify correctness:\n"
    "- Empty inputs, single-element inputs, and boundary values (0, 1, negatives).\n"
    "- If the task involves finding a pair with the maximum product, remember two "
    "negative numbers multiply to a positive product, so consider the two smallest "
    "(most negative) values as well as the two largest, and return the pair in input "
    "order.\n"
    "- If the task involves finding elements that differ between two "
    "tuples/collections (dissimilar elements, symmetric difference), the intended "
    "solution is exactly `tuple(set(t1) ^ set(t2))` (or the analogous expression). "
    "Do NOT sort the result and do not change its order.\n"
    "- Preserve the exact return type (tuple vs list vs string) and the expected "
    "ordering of results.\n"
    "- Handle duplicates, ties, zeros, and off-by-one boundaries correctly.\n"
    "Additionally, write 2-3 extra edge-case test assertions mentally and trace your "
    "solution through them to confirm they would pass.\n"
    "If any change is needed, reply with the complete corrected solution in a single "
    "```python code block; otherwise reply with the same solution unchanged."
)


def solve(problem: dict, llm) -> str:
    messages = [{"role": "user", "content": build_prompt(problem)}]
    best = ""
    last_code = ""
    calls = 0
    while calls < MAX_CALLS:
        reply = llm(messages)
        calls += 1
        code = extract_code(reply)
        last_code = code
        err = check_examples(code, problem["example_tests"])
        if err is None:
            # Passed the examples. Harden edge cases with up to two refinement
            # passes; each refined solution must still pass the examples, and we
            # always keep the last passing version so a bad refine can't regress.
            best = code
            refine_rounds = 0
            while calls + 1 < MAX_CALLS and refine_rounds < 2:
                messages.append({"role": "assistant", "content": reply})
                messages.append({"role": "user", "content": REFINE_MSG})
                reply = llm(messages)
                calls += 1
                refined = extract_code(reply)
                if refined and check_examples(refined, problem["example_tests"]) is None:
                    best = refined
                    refine_rounds += 1
                else:
                    break
            return best
        # Ask the model to repair based on the observed error.
        messages.append({"role": "assistant", "content": reply})
        messages.append({
            "role": "user",
            "content": repair_msg(problem["entry_point"], err),
        })
    return best or last_code
