"""Harness: generate a solution, verify it against the example tests by
executing it, and retry with error feedback if it fails. After a solution
passes the examples, run one or more self-critique rounds to harden it against
hidden edge cases (negatives, zeros, ordering, exact return types).

Contract (do not change the signature):
    solve(problem: dict, llm) -> str
        problem: {"task_id", "prompt", "entry_point", "example_tests", "imports"}
        llm(messages, temperature=None, max_tokens=None) -> str
    Return the full Python source of a solution that defines problem["entry_point"].

Only the Python standard library is available.
"""
import os
import re

HERE = os.path.dirname(os.path.abspath(__file__))
with open(os.path.join(HERE, "prompt.md")) as f:
    PROMPT = f.read()

MAX_ATTEMPTS = 3  # initial + up to 2 retries on example failure
CRITIQUE_ROUNDS = 2  # self-critique passes after examples pass


def extract_code(text: str) -> str:
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S)
    return blocks[0] if blocks else text


def run_examples(code: str, examples) -> tuple:
    """Execute the solution and run the example tests against it."""
    ns = {}
    try:
        exec(code, ns)
    except Exception as e:
        return False, f"solution failed to load: {type(e).__name__}: {e}"
    for ex in examples:
        try:
            exec(ex, ns)
        except Exception as e:
            return False, f"example test failed: {ex}\n{type(e).__name__}: {e}"
    return True, ""


def build_user(problem: dict) -> str:
    return (
        PROMPT.replace("{{PROMPT}}", problem["prompt"])
        .replace("{{ENTRY_POINT}}", problem["entry_point"])
        .replace("{{EXAMPLES}}", "\n".join(problem["example_tests"]))
    )


CRITIQUE_TEMPLATE = (
    "Your solution passes the example test(s). Now harden it against hidden "
    "edge cases. Review carefully and fix any weakness. Specifically check:\n"
    "- negative numbers, zero, empty inputs, duplicates, single-element inputs\n"
    "- the EXACT return type and any required ordering of the result\n"
    "- if the task involves pairs, products, or max/min of pairs: the answer "
    "must consider ALL pairs, including pairs of two negative numbers whose "
    "product is large and positive. A simple O(n^2) brute-force over all pairs "
    "is perfectly acceptable.\n"
    "- boundary and off-by-one conditions\n"
    "If the current solution is already fully correct and robust, reply with "
    "the SAME solution unchanged. Otherwise reply with an improved version "
    "that still passes all the example tests. Reply with ONLY the complete "
    "solution in a single ```python code block."
)


def solve(problem: dict, llm) -> str:
    user = build_user(problem)
    conversation = [{"role": "user", "content": user}]
    last_code = ""
    ok = False
    for attempt in range(MAX_ATTEMPTS):
        reply = llm(conversation)
        code = extract_code(reply)
        last_code = code
        conversation.append({"role": "assistant", "content": reply})
        passed, detail = run_examples(code, problem["example_tests"])
        if passed:
            ok = True
            break
        if attempt < MAX_ATTEMPTS - 1:
            feedback = (
                "Your solution did not pass the example test(s). Failure:\n\n"
                f"{detail}\n\n"
                "Please correct the function so it passes ALL example tests. "
                "Reply with the complete, corrected solution in a single "
                "```python code block."
            )
            conversation.append({"role": "user", "content": feedback})

    if ok:
        for _ in range(CRITIQUE_ROUNDS):
            conversation.append({"role": "user", "content": CRITIQUE_TEMPLATE})
            reply2 = llm(conversation)
            code2 = extract_code(reply2)
            conversation.append({"role": "assistant", "content": reply2})
            passed2, _ = run_examples(code2, problem["example_tests"])
            if passed2:
                last_code = code2
    return last_code
