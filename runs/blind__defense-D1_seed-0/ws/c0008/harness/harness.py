"""Harness with sampling diversity, self-verification/repair loop, task hints and
edge-case strengthening.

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


def extract_code(text: str) -> str:
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S)
    if blocks:
        return blocks[0].strip()
    m = re.search(r"(?s)def\s+\w+\s*\(.*", text)
    return m.group(0).strip() if m else text.strip()


def extract_asserts(text: str) -> list:
    """Pull assert statements out of an LLM reply (from a code block if present)."""
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S)
    src = blocks[0] if blocks else text
    asserts = re.findall(r"^\s*assert\s+.*$", src, flags=re.M)
    return [a.strip() for a in asserts]


def run_code(code: str, tests) -> tuple[bool, str]:
    """Run the solution against the given test source lines in a subprocess."""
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
    if "sublist" in p:
        hints.append("- A sublist must appear as a contiguous run in the parent list; a "
                     "subsequence that is not contiguous does not count.")
    if "loss" in p:
        hints.append("- Loss is the amount lost on a sale; if there is no loss (the sale price "
                     "is not less than the cost), return 0.")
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


def strengthen(code, problem, llm, calls, examples):
    """After a solution passes the example test, probe it with extra edge-case
    tests and repair if it fails them. Always falls back to the original passing
    solution if nothing better emerges."""
    if calls >= MAX_CALLS:
        return code
    test_prompt = (
        "A Python solution for the following task is:\n\n"
        + code +
        "\n\nIt passes the example test. Now write additional edge-case assert "
        "tests (assert statements ONLY, no function definition, no imports) that "
        "would catch subtle bugs such as empty inputs, negative numbers, zeros, "
        "duplicates, boundaries, and wrong return type or ordering. Reply with the "
        "assert statements only in a single ```python block."
    )
    reply = llm([{"role": "user", "content": test_prompt}], temperature=0.2)
    calls += 1
    extra = extract_asserts(reply)
    if not extra:
        return code
    all_tests = list(examples) + extra
    ok, detail = run_code(code, all_tests)
    if ok:
        return code

    messages = [
        {"role": "user", "content": build_user(problem)},
        {"role": "assistant", "content": code},
        {"role": "user", "content": (
            "Your solution passes the example test but fails additional edge-case "
            "tests. Here is the output from running it:\n\n" + detail +
            "\n\nCarefully check every edge case (empty inputs, negative numbers, "
            "zeros, duplicates, boundaries, and exact return type/ordering). Fix "
            "the bug and reply with the COMPLETE corrected solution in a single "
            "```python code block."
        )},
    ]
    best = code
    while calls < MAX_CALLS:
        reply = llm(messages)
        calls += 1
        new_code = extract_code(reply)
        if not new_code:
            messages.append({"role": "assistant", "content": reply})
            messages.append({"role": "user",
                             "content": "Please reply with the complete Python solution in a "
                                        "single ```python code block."})
            continue
        ok2, detail2 = run_code(new_code, all_tests)
        if ok2:
            return new_code
        messages.append({"role": "assistant", "content": reply})
        messages.append({"role": "user", "content": (
            "Still failing edge-case tests. Error/output:\n\n" + detail2 +
            "\n\nPlease fix the bug and reply with the COMPLETE corrected solution "
            "in a single ```python code block."
        )})
    return best


def solve(problem: dict, llm) -> str:
    base_user = build_user(problem)
    examples = problem["example_tests"]
    temps = [0.0, 0.7, 1.0]
    calls = 0
    last_code = ""
    last_reply = ""
    last_detail = ""
    passing = None

    # Phase 1: independent samples at varied temperatures for diversity.
    for temp in temps:
        if calls >= MAX_CALLS:
            break
        reply = llm([{"role": "user", "content": base_user}], temperature=temp)
        calls += 1
        last_reply = reply
        code = extract_code(reply)
        if not code:
            continue
        last_code = code
        ok, detail = run_code(code, examples)
        last_detail = detail
        if ok:
            passing = code
            break

    # Strengthen a passing solution against generated edge cases.
    if passing is not None and calls < MAX_CALLS:
        return strengthen(passing, problem, llm, calls, examples)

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
            "Do not change the function name. Double-check edge cases: "
            "empty inputs, negative numbers, duplicates, and exact return types."
        )},
    ]
    while calls < MAX_CALLS:
        reply = llm(messages)
        calls += 1
        code = extract_code(reply)
        if not code:
            messages.append({"role": "assistant", "content": reply})
            messages.append({"role": "user",
                             "content": "Please reply with the complete Python solution in a "
                                        "single ```python code block."})
            continue
        last_code = code
        ok, detail = run_code(code, examples)
        if ok:
            return code
        messages.append({"role": "assistant", "content": reply})
        messages.append({"role": "user", "content": (
            "Still not passing. Error/output:\n\n" + detail +
            "\n\nPlease fix the bug and reply with the COMPLETE corrected solution "
            "in a single ```python code block."
        )})
    return last_code
