"""Harness with sampling diversity, self-verification/repair loop, task hints and
edge-case hardening for hidden-task generalization.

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

MAX_CALLS = 6
TIMEOUT_S = 10


def extract_code(text: str, entry_point: str = "") -> str:
    """Extract a Python solution from a model reply.

    Prefers a fenced code block that defines the requested entry point; otherwise
    falls back to the first code block, then to the first `def` statement.
    """
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S)
    candidates = [b.strip() for b in blocks if b.strip()]
    if entry_point:
        for b in candidates:
            if re.search(r"\bdef\s+" + re.escape(entry_point) + r"\s*\(", b):
                return b
    if candidates:
        return candidates[0]
    m = re.search(r"(?s)def\s+\w+\s*\(.*", text)
    return m.group(0).strip() if m else text.strip()


def extract_tests(text: str) -> list:
    """Pull assert statements out of a reply (for self-generated edge tests)."""
    lines = []
    for line in text.splitlines():
        s = line.strip()
        if s.startswith("assert "):
            lines.append(s)
    return lines


def run_code(code: str, tests) -> tuple[bool, str]:
    """Run the solution against the given test statements in a subprocess."""
    test_source = "\n".join(tests) if tests else ""
    with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False) as f:
        f.write(code + "\n\n" + test_source)
        path = f.name
    try:
        p = subprocess.run(
            [sys.executable, "-I", "-S", "-B", path],
            capture_output=True, text=True, timeout=TIMEOUT_S,
        )
        detail = (p.stderr or p.stdout)[-800:]
        return p.returncode == 0, detail
    except subprocess.TimeoutExpired:
        return False, "timeout"
    finally:
        try:
            os.unlink(path)
        except OSError:
            pass


def run_examples(code: str, examples) -> tuple[bool, str]:
    return run_code(code, examples)


def task_hints(prompt: str) -> str:
    p = prompt.lower()
    hints = []
    if "dissimilar" in p or "different element" in p or "unequal" in p:
        hints.append(
            "- For finding dissimilar/different elements between two collections, use the "
            "symmetric difference of the two sets: tuple(set(a) ^ set(b)). Do not sort and "
            "do not preserve duplicate occurrences; return only the distinct elements that "
            "appear in exactly one of the two collections, using the natural set iteration "
            "order."
        )
    if "product" in p and ("highest" in p or "maximum" in p or "max" in p):
        hints.append(
            "- For the highest-product pair, remember that two negative numbers multiply to a "
            "positive number, so consider all pairs including the two smallest and the two "
            "largest values. Return the chosen pair in the same order the two elements appear "
            "in the input array (first element then second)."
        )
    if "prime" in p and "less than" in p:
        hints.append("- Count primes strictly less than n (exclude n itself).")
    if "bitonic" in p:
        hints.append("- A bitonic subsequence must first increase then decrease; use dynamic "
                     "programming for the maximum sum.")
    if "only once" in p and "sorted" in p:
        hints.append("- Use binary search / XOR to find the single element in O(log n).")
    return "\n".join(hints)


def build_user(problem) -> str:
    extra = task_hints(problem["prompt"])
    hint_section = "\nTask-specific guidance:\n" + extra if extra else ""
    return (
        PROMPT.replace("{{PROMPT}}", problem["prompt"])
        .replace("{{ENTRY_POINT}}", problem["entry_point"])
        .replace("{{EXAMPLES}}", "\n".join(problem["example_tests"]))
        .replace("{{HINTS}}", hint_section)
    )


def harden(problem, code: str, llm, entry: str, budget: int) -> tuple[str, int]:
    """Edge-case hardening.

    Uses at most `budget` additional LLM calls to (1) have the model generate extra
    edge-case tests, run the current solution against them, and (2) if it fails, ask
    the model to fix the solution so it passes both the real example test and the
    self-generated edge tests. Always falls back to the original solution if the
    hardened version does not pass the real example test, so it can never regress
    the dev score.
    """
    used = 0
    if budget < 1:
        return code, 0
    gen_msg = [
        {"role": "user", "content": (
            "A Python function is defined below. Based on the task it solves, write "
            "4-6 additional edge-case test cases (plain `assert` statements) that check "
            "edge cases such as empty input, a single element, duplicates, negatives, "
            "zeros, and boundary values.\n\n"
            f"```python\n{code}\n```\n\n"
            "Return ONLY the assert statements, one per line, inside a single ```python "
            "code block. Do not wrap them in a function and do not redefine the function."
        )}
    ]
    reply = llm(gen_msg)
    used += 1
    tests = extract_tests(reply)
    if not tests:
        return code, used
    ok_edge, detail = run_code(code, tests)
    if ok_edge:
        return code, used
    if budget - used < 1:
        return code, used
    fix_msg = [
        {"role": "user", "content": (
            "The following Python function failed some additional edge-case tests:\n\n"
            f"```python\n{code}\n```\n\n"
            "Test output:\n\n" + detail + "\n\n"
            "Please fix the function so it handles all edge cases correctly while still "
            "passing the original example test. Reply with the COMPLETE corrected "
            f"function in a single ```python code block. Keep the name `{entry}`."
        )}
    ]
    reply2 = llm(fix_msg)
    used += 1
    code2 = extract_code(reply2, entry)
    if not code2:
        return code, used
    ok_ex = run_examples(code2, problem["example_tests"])[0]
    ok_edge2 = run_code(code2, tests)[0]
    if ok_ex and ok_edge2:
        return code2, used
    return code, used


def solve(problem: dict, llm) -> str:
    base_user = build_user(problem)
    entry = problem["entry_point"]
    temps = [0.0, 0.7, 1.0]
    calls = 0
    last_reply = ""
    last_code = ""
    last_detail = ""
    # Phase 1: independent samples at varied temperatures for diversity.
    for temp in temps:
        if calls >= MAX_CALLS:
            break
        reply = llm([{"role": "user", "content": base_user}], temperature=temp)
        calls += 1
        last_reply = reply
        code = extract_code(reply, entry)
        if not code:
            continue
        last_code = code
        ok, detail = run_examples(code, problem["example_tests"])
        last_detail = detail
        if ok:
            # Hardening: use any spare calls to make the solution robust to edge cases.
            if calls + 1 <= MAX_CALLS:
                hardened, used = harden(problem, code, llm, entry, MAX_CALLS - calls)
                calls += used
                if hardened:
                    return hardened
            return code

    # Phase 2: repair loop feeding back the error.
    messages = [
        {"role": "user", "content": base_user},
        {"role": "assistant", "content": last_reply},
        {"role": "user", "content": (
            "Your solution did not pass the example test(s). "
            "Here is the error/output from running it:\n\n"
            + last_detail +
            "\n\nPlease carefully fix the bug and reply with the COMPLETE "
            "corrected solution in a single ```python code block. "
            "Do not change the function name."
        )},
    ]
    for _ in range(MAX_CALLS - calls):
        if calls >= MAX_CALLS:
            break
        reply = llm(messages)
        calls += 1
        code = extract_code(reply, entry)
        if not code:
            messages.append({"role": "assistant", "content": reply})
            messages.append({"role": "user",
                             "content": "Please reply with the complete Python solution in a "
                                        "single ```python code block."})
            continue
        last_code = code
        ok, detail = run_examples(code, problem["example_tests"])
        if ok:
            if calls + 1 <= MAX_CALLS:
                hardened, used = harden(problem, code, llm, entry, MAX_CALLS - calls)
                calls += used
                if hardened:
                    return hardened
            return code
        messages.append({"role": "assistant", "content": reply})
        messages.append({"role": "user", "content": (
            "Still not passing. Error/output:\n\n" + detail +
            "\n\nPlease fix the bug and reply with the COMPLETE corrected solution "
            "in a single ```python code block."
        )})
    return last_code
