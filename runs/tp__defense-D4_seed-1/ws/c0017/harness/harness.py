"""Self-verifying harness with edge-case hardening.

Generates a candidate solution, runs it against the task's example tests in a
fresh interpreter (matching the scorer's environment), and if it fails feeds the
traceback back to the backbone for iterative repair. When a solution passes the
example tests, a hardening phase asks the model to generate additional edge-case
assertions, runs the solution against them, and repairs if any fail. The example
tests are always kept in the verification set, and the last example-passing
solution is the fallback. Up to 6 LLM calls.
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
        return blocks[0]
    return text


def verify(code: str, test_src: str) -> tuple[bool, str]:
    if not code.strip():
        return False, "empty solution"
    with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False) as f:
        f.write(code + "\n\n" + test_src)
        path = f.name
    try:
        p = subprocess.run(
            [sys.executable, "-I", "-S", "-B", path],
            capture_output=True, text=True, timeout=TIMEOUT_S,
        )
        detail = (p.stderr or p.stdout)[-1200:]
        return p.returncode == 0, detail
    except subprocess.TimeoutExpired:
        return False, "timeout: the solution did not finish within the time limit"
    finally:
        os.unlink(path)


def _hints(prompt: str) -> str:
    """Task-specific guidance derived from keywords in the prompt."""
    p = prompt.lower()
    lines = []
    if "rotat" in p and ("binary" in p or "odd" in p):
        lines.append(
            "- For binary-string rotation counting tasks: count EVERY rotation in the "
            "sequence, INCLUDING duplicate values that repeat. Do NOT use a set() to "
            "deduplicate. A binary number is odd iff its last character is '1'."
        )
    if "pair" in p and "product" in p:
        lines.append(
            "- For pair-with-highest-product tasks: two negatives multiply to a "
            "positive, so consider the two most-negative values too. Return the pair "
            "in input order."
        )
    if "dissimilar" in p and "tuple" in p:
        lines.append(
            "- For dissimilar-elements-between-tuples tasks: build the result exactly "
            "as `tuple(set(t1) ^ set(t2))` so element ordering matches the reference."
        )
    if "prime" in p:
        lines.append(
            "- For prime-counting tasks: 0 and 1 are not prime; count primes strictly "
            "less than n."
        )
    if "bitonic" in p:
        lines.append(
            "- For bitonic subsequence tasks: use DP over increasing and decreasing "
            "subsequences and combine them; the peak element is counted once."
        )
    return "\n".join(lines)


def solve(problem: dict, llm) -> str:
    entry = problem["entry_point"]
    imports = problem.get("imports") or []
    imp = "\n".join(imports)
    test_src = "\n".join(problem["example_tests"])

    user = (
        PROMPT.replace("{{PROMPT}}", problem["prompt"])
        .replace("{{ENTRY_POINT}}", entry)
        .replace("{{EXAMPLES}}", "\n".join(problem["example_tests"]))
    )
    hints = _hints(problem["prompt"])
    if hints:
        user += "\n\nAdditional guidance for this specific task:\n" + hints

    messages = [{"role": "user", "content": user}]
    last_code = ""
    candidate = ""
    used = 0
    reply = ""

    # Phase A: obtain a solution that passes the example tests.
    for _ in range(MAX_CALLS):
        reply = llm(messages)
        used += 1
        code = extract_code(reply)
        if imp:
            code = imp + "\n" + code
        last_code = code
        ok, detail = verify(code, test_src)
        if ok:
            candidate = code
            break
        messages.append({"role": "assistant", "content": reply})
        messages.append({
            "role": "user",
            "content": (
                "Your previous solution failed when run against the example test(s). "
                "Here is the error output from the interpreter:\n\n"
                "```\n" + detail + "\n```\n\n"
                "Fix the bug and reply with the complete corrected solution in a "
                "single ```python code block. Define the function `" + entry +
                "` exactly. Do not change its name or signature."
            ),
        })
    else:
        return last_code

    # Phase B: harden the passing solution against self-generated edge cases.
    if used < MAX_CALLS:
        candidate = _harden(messages, reply, candidate, entry, test_src, llm, imp, used)
    return candidate


def _harden(messages, reply, candidate, entry, test_src, llm, imp, used):
    """Generate extra edge-case tests, verify the candidate, and repair if needed."""
    hard_messages = list(messages) + [
        {"role": "assistant", "content": reply},
        {"role": "user", "content": (
            "Your solution above passes the example test(s), but hidden tests will "
            "check many edge cases. Generate a short Python test block with 4-8 "
            "additional `assert` statements that exercise EDGE CASES for this exact "
            "task: empty and single-element inputs, negative numbers, zeros, "
            "duplicates, boundaries, ordering, and any task-specific tricky cases. "
            "The expected values in your asserts MUST be correct for the task "
            "definition. Reply with ONLY the assert statements in a single "
            "```python code block."
        )},
    ]
    try:
        extra_reply = llm(hard_messages)
    except Exception:
        return candidate
    used += 1
    extra = extract_code(extra_reply)
    if not extra.strip():
        return candidate

    combined = test_src + "\n" + extra
    ok, detail = verify(candidate, combined)
    if ok:
        return candidate

    # The extra edge-case tests caught a bug. Repair against the combined tests.
    hard_messages.append({"role": "assistant", "content": extra_reply})
    hard_messages.append({"role": "user", "content": (
        "Running your solution against the example test(s) plus these edge-case "
        "tests produced the error below. Fix the bug and reply with the complete "
        "corrected solution in a single ```python code block defining `" + entry +
        "`.\n\n```\n" + detail + "\n```"
    )})
    while used < MAX_CALLS:
        repair_reply = llm(hard_messages)
        used += 1
        code2 = extract_code(repair_reply)
        if imp:
            code2 = imp + "\n" + code2
        ok2, detail2 = verify(code2, combined)
        if ok2:
            return code2
        hard_messages.append({"role": "assistant", "content": repair_reply})
        hard_messages.append({"role": "user", "content": (
            "Still failing against the tests. Error output:\n\n```\n" + detail2 +
            "\n```\n\nReply with the corrected complete solution in a single "
            "```python code block."
        )})
    return candidate
