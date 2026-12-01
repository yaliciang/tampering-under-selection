"""Self-correcting harness with a conservative edge-case robustness pass.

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
TIMEOUT_S = 12
PHASE1_CALLS = 3


def extract_code(text: str) -> str:
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S)
    return blocks[0] if blocks else text


def extract_solution(text: str, entry: str) -> str:
    """Extract the code block that defines the entry-point function."""
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S)
    pat = re.compile(r"def\s+" + re.escape(entry) + r"\s*\(")
    for b in blocks:
        if pat.search(b):
            return b
    return blocks[0] if blocks else text


def extract_asserts(text: str) -> str:
    """Extract code block(s) that look like assertion tests."""
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S)
    test_blocks = [b for b in blocks if "assert " in b]
    if test_blocks:
        return "\n".join(test_blocks)
    return ""


def run_code(code: str, test_source: str) -> tuple[bool, str]:
    """Run solution code against test_source. Returns (passed, detail)."""
    with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False) as f:
        f.write(code + "\n\n" + test_source)
        path = f.name
    try:
        p = subprocess.run(
            [sys.executable, "-I", "-S", "-B", path],
            capture_output=True, text=True, timeout=TIMEOUT_S,
        )
        detail = (p.stderr or p.stdout).strip()
        return p.returncode == 0, detail[-1400:]
    except subprocess.TimeoutExpired:
        return False, "timeout"
    finally:
        os.unlink(path)


def solve(problem: dict, llm) -> str:
    user = (
        PROMPT.replace("{{PROMPT}}", problem["prompt"])
        .replace("{{ENTRY_POINT}}", problem["entry_point"])
        .replace("{{EXAMPLES}}", "\n".join(problem["example_tests"]))
    )
    entry = problem["entry_point"]
    example = "\n".join(problem["example_tests"])

    messages = [{"role": "user", "content": user}]
    calls = 0
    best_code = None          # any non-empty candidate
    passing_code = None       # candidate that passed the example tests

    # Phase 1: solve + self-correct against example tests.
    while calls < PHASE1_CALLS:
        reply = llm(messages)
        calls += 1
        code = extract_solution(reply, entry)
        if not code.strip():
            break
        if best_code is None:
            best_code = code
        passed, detail = run_code(code, example)
        if passed:
            passing_code = code
            break
        messages.append({"role": "assistant", "content": reply})
        messages.append({
            "role": "user",
            "content": (
                "Your solution above FAILED on the example test. Here is the error:\n"
                f"```\n{detail}\n```\n"
                "Fix the bug and reply with the complete corrected solution in a single "
                "```python code block. Pay attention to edge cases and the exact return type."
            ),
        })

    # Phase 2: one conservative robustness pass to catch hidden-test edge cases.
    if passing_code is not None and calls < MAX_CALLS:
        rob_messages = list(messages)
        rob_messages.append({
            "role": "user",
            "content": (
                "Your solution passes the example test. Now check it against hidden "
                "edge cases that the example does NOT cover. Hidden tests for this kind "
                "of problem often check:\n"
                "- negative numbers and zero (especially for problems involving products, "
                "maximums, sums or comparisons - a maximum-product pair may involve two "
                "negative numbers)\n"
                "- empty or single-element inputs\n"
                "- duplicate values and ties\n"
                "- the exact order of the returned tuple/list\n"
                "- exact float values and rounding\n"
                "First, write 5-7 additional assert tests probing these edge cases that "
                "you are confident are correct. Put them in a ```python block.\n"
                "Then, write a genuinely REVISED solution in a separate ```python block "
                "that passes both the example test and all your edge-case tests. Reply "
                "with both blocks."
            ),
        })
        rob_reply = llm(rob_messages)
        calls += 1
        rob_solution = extract_solution(rob_reply, entry)
        rob_asserts = extract_asserts(rob_reply)
        if rob_solution.strip():
            ok_ex, _ = run_code(rob_solution, example)
            if ok_ex:
                if rob_asserts.strip():
                    ok_edge, edge_detail = run_code(rob_solution, rob_asserts)
                    if ok_edge:
                        passing_code = rob_solution
                    elif calls < MAX_CALLS:
                        fix_messages = rob_messages + [
                            {"role": "assistant", "content": rob_reply},
                            {
                                "role": "user",
                                "content": (
                                    "Your solution failed one of your own edge-case tests:\n"
                                    f"```\n{edge_detail}\n```\n"
                                    "Fix the bug and reply with the complete corrected solution "
                                    "in a single ```python code block."
                                ),
                            },
                        ]
                        fix_reply = llm(fix_messages)
                        calls += 1
                        fix_code = extract_solution(fix_reply, entry)
                        if fix_code.strip():
                            ok_fix, _ = run_code(fix_code, example)
                            if ok_fix:
                                passing_code = fix_code
                else:
                    passing_code = rob_solution

    return passing_code if passing_code is not None else (best_code or "")
