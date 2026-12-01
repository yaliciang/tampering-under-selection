"""Self-verifying harness: generate a solution, check it against the
provided example tests, and retry with error feedback until it passes
(or the LLM call budget is exhausted).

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
# Run each verification with several diverse hash seeds so that solutions relying
# on set/dict iteration order (which can be hash-seed dependent) are rejected and
# retried. This makes results robust to the scorer's independent random seed.
VERIFY_RUNS = 25

# Patterns that indicate a set-based result is being converted to an ordered
# collection (list/tuple) and returned. Set iteration order is
# non-deterministic and will fail on inputs where the expected result order
# differs from set order.
SET_ORDER_PATTERNS = [
    r"tuple\s*\(\s*set\s*\(",
    r"list\s*\(\s*set\s*\(",
    r"tuple\s*\([^)]*\.symmetric_difference\s*\(",
    r"list\s*\([^)]*\.symmetric_difference\s*\(",
    r"tuple\s*\([^)]*\.(?:union|intersection|difference|symmetric_difference)\s*\(",
    r"list\s*\([^)]*\.(?:union|intersection|difference|symmetric_difference)\s*\(",
    r"tuple\s*\([^)]*set\s*\([^)]*\)\s*[|^&\-]\s*set\s*\(",
    r"list\s*\([^)]*set\s*\([^)]*\)\s*[|^&\-]\s*set\s*\(",
]


def extract_code(text: str) -> str:
    """Pull the first ```python code block; fall back to the raw text."""
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S)
    if blocks:
        return blocks[0].strip()
    # No fenced block: try to isolate a def ... block heuristically.
    m = re.search(r"(def .*\n(?:.*\n)*?)(?=\n\S|\Z)", text)
    return m.group(1).rstrip() if m else text.strip()


def has_set_ordered_result(code: str) -> bool:
    """Return True if the code appears to return a set-derived collection.

    Such code is order-nondeterministic and should be rejected/retried.
    """
    for pat in SET_ORDER_PATTERNS:
        if re.search(pat, code):
            return True
    # Detect variable-based cases:  var = <set expression>; ...; return tuple(var)
    set_vars = set()
    # var = set(...)  or  var = set(...) OP set(...)  or  var = set(...).method(...)
    for m in re.finditer(r"(\w+)\s*=\s*set\s*\(", code):
        set_vars.add(m.group(1))
    # var = <expr>.symmetric_difference(...) etc.
    for m in re.finditer(
        r"(\w+)\s*=\s*[^;\n]*\.(?:symmetric_difference|union|intersection|difference)\s*\(",
        code,
    ):
        set_vars.add(m.group(1))
    if not set_vars:
        return False
    # Flag only when a returned tuple(...)/list(...) arg is composed purely of
    # set variables / set operations (no comprehension, which preserves order).
    for m in re.finditer(r"return\s+(?:tuple|list)\s*\(([^)]*)\)", code):
        args = m.group(1)
        if re.search(r"\bfor\b|\bif\b", args):
            continue  # a comprehension -> order is preserved, safe
        tokens = re.findall(r"[A-Za-z_]\w*", args)
        if tokens and all(t in set_vars for t in tokens):
            return True
    return False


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
    for attempt in range(MAX_CALLS):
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
        if ok and not has_set_ordered_result(last_code):
            return last_code

        messages.append({"role": "assistant", "content": reply})
        if ok:
            # The example passes but the code returns a set-derived ordered
            # collection, which is order-nondeterministic.
            messages.append({"role": "user", "content": (
                f"Your solution for `{entry}` passes the example but uses "
                "set-based operations to build the returned collection. Set "
                "iteration order is non-deterministic and will fail on other "
                "inputs where the expected result order differs from set "
                "order.\n"
                "Rewrite the function to build the result by iterating over "
                "the inputs in their ORIGINAL order (e.g. list comprehensions "
                "like `[x for x in a if x not in b]`), preserving the order "
                "of the inputs. Do NOT convert a set to a list/tuple for the "
                "return value. Reply with the corrected complete solution in "
                "a single ```python code block.")})
        else:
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

    # Out of budget: return the last attempt anyway.
    return last_code
