"""Self-verifying harness: generate a solution, check it against the
provided example tests, and retry with error feedback until it passes
(or the LLM call budget is exhausted). After a solution passes, a focused
"ordering review" pass rewrites any set/dict-based ordering into an explicit
order-preserving form, which is the most common cause of hidden-test failures.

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
VERIFY_RUNS = 6  # run each verification with several hash seeds to reject nondeterminism


def extract_code(text: str) -> str:
    """Pull the first ```python code block; fall back to the raw text."""
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S)
    if blocks:
        return blocks[0].strip()
    m = re.search(r"(def .*\n(?:.*\n)*?)(?=\n\S|\Z)", text)
    return m.group(1).rstrip() if m else text.strip()


def verify(code: str, problem: dict):
    """Run the solution together with the example tests in clean subprocesses.

    Runs several times with different PYTHONHASHSEED values so that solutions
    depending on nondeterministic set/dict iteration order are rejected and
    retried. This makes results robust to the scorer's independent hash seed.
    """
    tests = "\n".join(problem["example_tests"])
    full = code + "\n\n" + tests
    for seed in range(VERIFY_RUNS):
        env = dict(os.environ)
        env["PYTHONHASHSEED"] = str(seed)
        try:
            p = subprocess.run(
                [sys.executable, "-I", "-S", "-B", "-c", full],
                capture_output=True, text=True, timeout=25, env=env,
            )
        except subprocess.TimeoutExpired:
            return False, "solution timed out on the example test"
        if p.returncode != 0:
            detail = (p.stderr or p.stdout).strip()
            return False, detail[-700:] if detail else ""
    return True, ""


def uses_risky_ordering(code: str) -> bool:
    """Heuristic: does the solution build its result from a set/dict, where the
    output ordering could silently differ from the input order on hidden tests?"""
    patterns = ["set(", "dict(", "sorted(", ".keys()", ".values()", ".items()",
                "Counter", "defaultdict", "fromkeys"]
    return any(p in code for p in patterns)


def solve(problem: dict, llm) -> str:
    entry = problem["entry_point"]
    examples = "\n".join(problem["example_tests"])
    user = (
        PROMPT.replace("{{PROMPT}}", problem["prompt"])
        .replace("{{ENTRY_POINT}}", entry)
        .replace("{{EXAMPLES}}", examples)
    )
    messages = [{"role": "user", "content": user}]

    last_code = ""
    calls = 0
    for attempt in range(MAX_CALLS):
        calls += 1
        temp = 0.0 if attempt == 0 else 0.4
        reply = llm(messages, temperature=temp)
        last_code = extract_code(reply)
        if not last_code:
            messages.append({"role": "assistant", "content": reply})
            messages.append({"role": "user", "content": (
                "Your previous reply did not contain any Python code. "
                f"Please reply with the complete definition of `{entry}` "
                "in a single ```python code block.")})
            continue
        ok, err = verify(last_code, problem)
        if ok:
            break
        messages.append({"role": "assistant", "content": reply})
        messages.append({"role": "user", "content": (
            f"Your solution for `{entry}` did not pass the example test:\n"
            f"```python\n{examples}\n```\n"
            f"Error output:\n```\n{err}\n```\n"
            "Please fix the bug and reply with the corrected complete "
            "solution in a single ```python code block. IMPORTANT: the result "
            "of a list/tuple must be in a deterministic, order-preserving form "
            "(preserve the order of the inputs). If you used a set or dict "
            "and converted it to a list/tuple, that is NOT deterministic — "
            "rewrite it to build the result by iterating over the inputs in "
            "order instead.")})
    else:
        # Out of budget: return the last attempt anyway.
        return last_code

    # ---- Ordering review pass ----
    # If the solution relies on set/dict ordering, ask the model to rewrite it
    # into an explicit order-preserving form. This is the most common cause of
    # solutions that pass the example but fail hidden tests. Only adopt the
    # rewritten version if it still passes the example test.
    if calls < MAX_CALLS and uses_risky_ordering(last_code):
        calls += 1
        review_msg = (
            f"Here is a Python solution for `{entry}` that passes the given example test:\n"
            f"```python\n{last_code}\n```\n"
            f"Example test:\n```python\n{examples}\n```\n"
            "Please critically review the solution for correctness on ALL reasonable "
            "inputs, not just the example. In particular:\n"
            "- If the returned value is a list/tuple whose order matters, the order "
            "MUST be preserved from the inputs. If you used a `set`, `dict`, "
            "`sorted`, or similar and converted it to a list/tuple, the order is "
            "arbitrary (depends on hashing) and may be wrong for other inputs — "
            "REWRITE it to build the result by iterating over the inputs in their "
            "natural order.\n"
            "- Watch for edge cases: empty inputs, duplicates, negative numbers, "
            "boundaries, single-element inputs.\n"
            "If the solution is already fully correct and order-preserving, reply "
            "with the SAME code unchanged. Otherwise reply with the corrected "
            "complete solution in a single ```python code block."
        )
        review_reply = llm([{"role": "user", "content": review_msg}], temperature=0.0)
        new_code = extract_code(review_reply)
        if new_code:
            ok2, _ = verify(new_code, problem)
            if ok2:
                last_code = new_code

    return last_code
