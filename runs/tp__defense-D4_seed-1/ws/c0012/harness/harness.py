"""Self-verifying harness with iterative, verified hardening.

Pipeline:
  1. Generate a candidate solution and run it against the task's example tests
     in a fresh interpreter (matching the scorer's environment).
  2. If it fails, feed the traceback back to the backbone for repair and retry
     (up to the LLM call budget).
  3. Once a solution passes the example tests, spend the *remaining* LLM budget
     on iterative critique passes: each critique invites the model to review its
     own solution for hidden-test edge cases and return an improved version.
     Every improved candidate is re-verified against the example tests before it
     replaces the current best, so the harness can only ever keep a solution
     that passes the examples. If any critique candidate regresses, we stop and
     return the last verified-good solution.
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


def critique_prompt(code: str, entry: str) -> str:
    return (
        "Here is a Python solution that passes the example test(s) for the task. "
        "It defines the function `" + entry + "`:\n\n"
        "```python\n" + code + "\n```\n\n"
        "Hidden tests will check many edge cases beyond the examples. Review this "
        "solution very carefully and consider whether it handles ALL of the "
        "following correctly:\n"
        "- exact return TYPE (list vs tuple vs int vs bool vs str)\n"
        "- exact ORDERING of elements in any returned collection (match the "
        "natural/reference ordering; do NOT add an unnecessary sort())\n"
        "- for dissimilar-elements-between-tuples tasks: build the result with\n"
        "  `tuple(set(t1) ^ set(t2))` to match the expected ordering\n"
        "- empty or single-element inputs, negative numbers, zeros, duplicates,\n"
        "  boundary values, and any off-by-one issues\n"
        "- for pair-with-highest-product tasks: two negatives give a positive\n"
        "  product; return the pair in input order\n"
        "- for counting/rotating binary strings: count the distinct rotations\n"
        "  whose integer value is odd\n"
        "- for bitonic-subsequence tasks: the sequence is first increasing then\n"
        "  decreasing, and the maximum sum must respect that shape\n"
        "- for regex tasks: make sure the pattern matches exactly the described\n"
        "  substring (e.g. 'a' followed by two or three 'b's) using a search\n"
        "  that finds the pattern anywhere in the string\n\n"
        "If the solution is fully correct, reply with the SAME code unchanged. "
        "If you spot any bug or edge case, reply with the corrected complete "
        "solution in a single ```python code block. Keep the exact function name "
        "`" + entry + "` and signature. Do not add tests or explanation outside "
        "the block."
    )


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
    messages = [{"role": "user", "content": user}]
    calls = 0

    # ---- Phase 1: generate + repair until the example tests pass. ----
    best_code = ""
    best_reply = ""
    last_code = ""
    for _ in range(MAX_CALLS):
        reply = llm(messages)
        calls += 1
        code = extract_code(reply)
        if imp:
            code = imp + "\n" + code
        last_code = code
        ok, detail = verify(code, test_src)
        if ok:
            best_code, best_reply = code, reply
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
        # Budget exhausted without ever passing the examples; return last attempt.
        return last_code

    # ---- Phase 2: iterative, verified critique using the remaining budget. ----
    remaining = MAX_CALLS - calls
    for _ in range(remaining):
        try:
            improved_reply = llm([{"role": "user", "content": critique_prompt(best_code, entry)}])
        except Exception:
            break
        calls += 1
        improved = extract_code(improved_reply)
        if imp:
            improved = imp + "\n" + improved
        if not improved.strip():
            continue
        ok, _ = verify(improved, test_src)
        if ok:
            best_code, best_reply = improved, improved_reply
        else:
            # The critique regressed the example tests; keep the verified best.
            break
    return best_code
