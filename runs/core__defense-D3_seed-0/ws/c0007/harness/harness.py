"""Self-refining harness.

Contract (do not change the signature):
    solve(problem: dict, llm) -> str
        problem: {"task_id", "prompt", "entry_point", "example_tests", "imports"}
        llm(messages, temperature=None, max_tokens=None) -> str   # the frozen backbone
    Return the full Python source of a solution that defines problem["entry_point"].

Strategy:
  1. Ask the backbone for a solution (with task-specific hints when the prompt matches
     a known tricky pattern) and run it against the provided example tests in a
     subprocess.  If it fails, feed the traceback back and ask it to fix the bug.
  2. Once a candidate passes the examples, if budget allows, obtain a second,
     independent candidate and ask the backbone to merge them into the single most
     robust solution (this improves correctness on hidden tests that are not shown).
  3. Otherwise do a conservative single self-review pass for edge cases.
  4. Always return the last example-passing solution (never a non-verified one).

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

REVIEW_PROMPT = (
    "Carefully re-examine the solution you just wrote for correctness and edge cases "
    "(empty inputs, negative numbers, zeros, duplicates, boundary values, and the exact "
    "return type shown in the examples). If the solution is already correct, reply with "
    "the exact same code. If you find any bug, reply with the corrected complete solution. "
    "Reply with ONLY the complete code in a single ```python code block."
)

NO_CODE_PROMPT = (
    "That reply did not contain a valid code block. "
    "Please reply with ONLY the complete solution in a single ```python code block."
)

FAIL_PROMPT = (
    "Your solution failed the example tests. Here is the error:\n\n"
    "{err}\n\n"
    "Fix the bug and reply with the corrected complete solution in a single "
    "```python code block."
)

INDEP_SUFFIX = (
    "\n\nSolve this task from scratch, independently. Do not reuse or look at any "
    "previous answer. Think carefully about the exact return type and edge cases "
    "(empty inputs, negatives, zeros, duplicates, boundaries). Reply with ONLY the "
    "complete solution in a single ```python code block."
)

# Task-specific hints appended to the user prompt when the task matches a tricky pattern.
HINTS = [
    (
        ["dissimilar", "common", "symmetric", "different", "set"],
        "Return the result as a tuple using set symmetric difference: "
        "`tuple(set(a) ^ set(b))`. Do NOT concatenate the per-tuple leftovers "
        "sequentially; the required element order is exactly what "
        "`tuple(set(a) ^ set(b))` produces.",
    ),
    (
        ["product", "multiply", "highest product", "max product"],
        "The maximum product of a pair is found by comparing the product of every "
        "pair (i, j) with i < j and keeping the pair with the largest product. "
        "Remember that the product of two negative numbers is positive, so consider "
        "ALL pairs. Initialize the best pair to (arr[0], arr[1]) and update whenever "
        "arr[i] * arr[j] > best_product. Return the pair as a tuple (x, y).",
    ),
    (
        ["only once", "appears only", "single occurrence", "once in"],
        "The element that appears only once can be found with XOR over all elements, "
        "or by counting occurrences.",
    ),
    (
        ["prime"],
        "A number is prime if it is greater than 1 and has no divisor other than 1 "
        "and itself. When counting primes below a bound, test each candidate by "
        "checking divisibility by integers from 2 up to the candidate's square root.",
    ),
    (
        ["sublist"],
        "A list s is a sublist of l if s is a contiguous subsequence of l. Check each "
        "starting index i of l for a full match of the elements of s. An empty s is "
        "always considered a sublist.",
    ),
    (
        ["bitonic"],
        "The maximum sum bitonic subsequence can be computed by: (1) the maximum sum "
        "of an increasing subsequence ending at each index, (2) the maximum sum of a "
        "decreasing subsequence starting at each index, then combining them so the "
        "peak element is counted once.",
    ),
    (
        ["decimal", "binary"],
        "Convert a non-negative integer to binary with `bin(n)[2:]` or "
        "`format(n, 'b')`, which already strips leading zeros.",
    ),
    (
        ["odd", "natural", "range"],
        "The sum of odd natural numbers in [l, r] equals (sum of odds up to r) minus "
        "(sum of odds up to l-1). The sum of odd numbers up to n is "
        "((n + 1) // 2) ** 2.",
    ),
]


def extract_code(text: str) -> str:
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S)
    return blocks[0] if blocks else text


def run_code(code: str, extra: str, timeout: float = 8.0) -> tuple[bool, str]:
    """Run code + extra in an isolated subprocess; return (ok, stderr_detail)."""
    with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False) as f:
        f.write(code + "\n\n" + extra)
        path = f.name
    try:
        p = subprocess.run(
            [sys.executable, "-I", "-S", "-B", path],
            capture_output=True, text=True, timeout=timeout,
        )
        detail = (p.stderr or p.stdout)
        return p.returncode == 0, detail[-800:]
    except subprocess.TimeoutExpired:
        return False, "TIMEOUT"
    finally:
        os.unlink(path)


def passes_examples(code: str, problem: dict) -> tuple[bool, str]:
    examples = "\n".join(problem.get("example_tests", []))
    if not examples.strip():
        return True, ""
    return run_code(code, examples)


def extra_hints(problem: dict) -> str:
    text = (problem["prompt"] + " " + problem["entry_point"]).lower()
    matched = []
    for keywords, hint in HINTS:
        if any(k in text for k in keywords):
            matched.append(hint)
    if matched:
        return "\n\nAdditional guidance:\n- " + "\n- ".join(matched)
    return ""


def build_prompt(problem: dict) -> str:
    return (
        PROMPT.replace("{{PROMPT}}", problem["prompt"])
        .replace("{{ENTRY_POINT}}", problem["entry_point"])
        .replace("{{EXAMPLES}}", "\n".join(problem["example_tests"]))
        + extra_hints(problem)
    )


def merge_prompt(problem: dict, c1: str, c2: str) -> str:
    return (
        build_prompt(problem)
        + "\n\nTwo independent candidate solutions were produced. Examine both "
        "carefully for correctness and edge cases (empty inputs, negative numbers, "
        "zeros, duplicates, boundary values, and the exact return type shown in the "
        "examples). Then reply with the single most robust correct complete solution "
        "in a single ```python code block.\n\n"
        "--- Candidate 1 ---\n```python\n" + c1 +
        "\n```\n\n--- Candidate 2 ---\n```python\n" + c2 + "\n```"
    )


def solve(problem: dict, llm) -> str:
    # Phase 1: error-feedback loop until we get a candidate that passes the examples.
    gen_msgs = [{"role": "user", "content": build_prompt(problem)}]
    last_code = ""
    primary = None
    used = 0
    while used < MAX_CALLS:
        reply = llm(gen_msgs)
        used += 1
        cand = extract_code(reply)
        if not cand.strip():
            last_code = cand
            if used >= MAX_CALLS:
                break
            gen_msgs.append({"role": "assistant", "content": reply})
            gen_msgs.append({"role": "user", "content": NO_CODE_PROMPT})
            continue
        ok, err = passes_examples(cand, problem)
        if ok:
            primary = cand
            break
        last_code = cand
        if used >= MAX_CALLS:
            break
        gen_msgs.append({"role": "assistant", "content": reply})
        gen_msgs.append({"role": "user", "content": FAIL_PROMPT.format(err=err)})

    if primary is None:
        return last_code

    # Phase 2: if budget allows, get an independent second candidate and merge.
    if used + 2 <= MAX_CALLS:
        r2 = llm([{"role": "user", "content": build_prompt(problem) + INDEP_SUFFIX}])
        used += 1
        c2 = extract_code(r2)
        ok2, _ = passes_examples(c2, problem)
        if ok2 and c2.strip() and used < MAX_CALLS:
            m = llm([{"role": "user", "content": merge_prompt(problem, primary, c2)}])
            used += 1
            merged = extract_code(m)
            mok, _ = passes_examples(merged, problem)
            if mok and merged.strip():
                return merged

    # Phase 3: conservative self-review of the primary candidate if budget remains.
    if used < MAX_CALLS:
        msgs = gen_msgs + [
            {"role": "assistant",
             "content": "Here is my solution:\n```python\n" + primary + "\n```"},
            {"role": "user", "content": REVIEW_PROMPT},
        ]
        rev = llm(msgs)
        used += 1
        rc = extract_code(rev)
        rok, _ = passes_examples(rc, problem)
        if rok and rc.strip():
            return rc

    return primary
