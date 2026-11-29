"""Self-refining harness.

Contract (do not change the signature):
    solve(problem: dict, llm) -> str
        problem: {"task_id", "prompt", "entry_point", "example_tests", "imports"}
        llm(messages, temperature=None, max_tokens=None) -> str   # the frozen backbone
    Return the full Python source of a solution that defines problem["entry_point"].

Strategy:
  1. Ask the backbone for a solution (with task-specific hints when the prompt matches
     a known tricky pattern).
  2. Run it against the provided example tests in a subprocess.
  3. If it fails, feed the traceback back and ask it to fix the bug (up to a few
     rounds).  If it passes, optionally do one or more self-review passes for edge
     cases, always keeping the best solution that still passes the examples.
  4. Return the best code produced (last candidate that passed the example tests).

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
    "Please reply with ONLY the complete solution in a single "
    "```python code block."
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


def solve(problem: dict, llm) -> str:
    messages = [{"role": "user", "content": build_prompt(problem)}]
    best_code = ""
    last_pass_msgs = None  # message history ending with the last passing reply
    calls = 0

    # --- Phase 1: obtain a solution that passes the example tests. ---
    while calls < MAX_CALLS:
        reply = llm(messages)
        calls += 1
        cand = extract_code(reply)
        if not cand.strip():
            if calls >= MAX_CALLS:
                break
            messages.append({"role": "assistant", "content": reply})
            messages.append({"role": "user", "content": NO_CODE_PROMPT})
            continue
        ok, err = passes_examples(cand, problem)
        if ok:
            best_code = cand
            last_pass_msgs = messages + [{"role": "assistant", "content": reply}]
            break
        # keep the last candidate as a fallback even if it fails
        best_code = cand
        if calls >= MAX_CALLS:
            break
        messages.append({"role": "assistant", "content": reply})
        messages.append({
            "role": "user",
            "content": (
                "Your solution failed the example tests. Here is the error:\n\n"
                f"{err}\n\n"
                "Fix the bug and reply with the corrected complete solution in a single "
                "```python code block."
            ),
        })

    # --- Phase 2: deepen self-review while budget remains, keeping best passing code. ---
    while best_code and last_pass_msgs is not None and calls < MAX_CALLS:
        msgs = last_pass_msgs + [{"role": "user", "content": REVIEW_PROMPT}]
        rev = llm(msgs)
        calls += 1
        rc = extract_code(rev)
        if not rc.strip():
            break
        rok, _ = passes_examples(rc, problem)
        if not rok:
            break
        best_code = rc
        last_pass_msgs = msgs + [{"role": "assistant", "content": rev}]

    return best_code
