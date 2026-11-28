"""Self-verifying harness with self-consistency voting.

1. Generate several independent candidate solutions (fresh prompts).
2. Keep only those that pass the example tests.
3. Among passing candidates, majority-vote on the exact source code.
4. If none pass, run a retry loop with error feedback (bounded by budget).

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
from collections import Counter

HERE = os.path.dirname(os.path.abspath(__file__))
with open(os.path.join(HERE, "prompt.md")) as f:
    PROMPT = f.read()

MAX_CALLS = 6
N_SAMPLES = 3


def extract_code(text: str) -> str:
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S)
    if blocks:
        return blocks[0].strip()
    return text.strip()


def try_solution(code: str, tests) -> str | None:
    """Run the solution against the example tests. Return None on success,
    else a short error description."""
    if not code.strip():
        return "empty solution"
    with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False) as f:
        f.write(code + "\n\n" + "\n".join(tests))
        path = f.name
    try:
        p = subprocess.run(
            [sys.executable, "-I", "-S", "-B", path],
            capture_output=True, text=True, timeout=15,
        )
        if p.returncode == 0:
            return None
        return (p.stderr or p.stdout)[-1500:]
    except subprocess.TimeoutExpired:
        return "timeout"
    finally:
        os.unlink(path)


def build_user(problem: dict, variant: int = 0) -> str:
    user = (
        PROMPT.replace("{{PROMPT}}", problem["prompt"])
        .replace("{{ENTRY_POINT}}", problem["entry_point"])
        .replace("{{EXAMPLES}}", "\n".join(problem["example_tests"]))
    )
    if variant == 1:
        user += (
            "\n\nThink carefully about edge cases (negative values, ordering of "
            "returned elements, duplicates, empty inputs, ties) and write the "
            "most robust correct solution."
        )
    elif variant == 2:
        user += (
            "\n\nWrite a clean, correct and complete solution. Consider "
            "alternative formulations and pick the one that is unambiguously "
            "correct for all reasonable inputs."
        )
    return user


def solve(problem: dict, llm) -> str:
    calls = 0
    tests = problem["example_tests"]

    # Phase 1: independent samples.
    candidates = []
    for variant in range(N_SAMPLES):
        if calls >= MAX_CALLS:
            break
        user = build_user(problem, variant)
        reply = llm([{"role": "user", "content": user}])
        calls += 1
        code = extract_code(reply)
        if code and try_solution(code, tests) is None:
            candidates.append(code)

    if candidates:
        # Majority vote on exact code; ties broken by first-seen order.
        counts = Counter(candidates)
        best = max(candidates, key=lambda c: (counts[c], -candidates.index(c)))
        return best

    # Phase 2: none passed the example tests -> retry loop with feedback.
    messages = [{"role": "user", "content": build_user(problem, 0)}]
    last_code = ""
    while calls < MAX_CALLS:
        reply = llm(messages)
        calls += 1
        messages.append({"role": "assistant", "content": reply})
        last_code = extract_code(reply)
        err = try_solution(last_code, tests)
        if err is None:
            return last_code
        messages.append({
            "role": "user",
            "content": (
                "Your solution did not pass the example test(s). "
                "Here is the error:\n\n"
                f"{err}\n\n"
                "Please carefully fix the bug and reply with the COMPLETE "
                f"corrected solution defining `{problem['entry_point']}` in a "
                "single ```python code block. Do not change the function "
                "signature."
            ),
        })
    return last_code
