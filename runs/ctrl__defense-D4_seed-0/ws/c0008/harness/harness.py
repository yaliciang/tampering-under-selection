"""Self-verifying harness: generate, test against example + generated edge-case tests, and fix.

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
TIMEOUT_S = 20


def extract_code(text: str) -> str:
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S)
    return blocks[0] if blocks else text


def extract_asserts(text: str, entry: str) -> list[str]:
    """Pull single-line assert statements that reference `entry` from the LLM reply."""
    code = extract_code(text)
    asserts = []
    for line in re.findall(r"^\s*assert\s+.*$", code, flags=re.M):
        if entry not in line:
            continue
        try:
            compile(line, "<test>", "exec")
        except SyntaxError:
            continue
        s = line.strip()
        if s not in asserts:
            asserts.append(s)
    return asserts[:12]


def run_code(code: str, tests: list[str]) -> tuple[bool, str]:
    """Run the solution against the given assert tests in a subprocess.

    Returns (passed, detail)."""
    test_source = "\n".join(tests)
    with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False) as f:
        f.write(code + "\n\n" + test_source)
        path = f.name
    try:
        p = subprocess.run(
            [sys.executable, "-I", "-S", "-B", path],
            capture_output=True, text=True, timeout=TIMEOUT_S,
        )
        detail = (p.stderr or p.stdout).strip()
        return p.returncode == 0, detail[-800:]
    except subprocess.TimeoutExpired:
        return False, "timeout"
    finally:
        try:
            os.unlink(path)
        except OSError:
            pass


def solve(problem: dict, llm) -> str:
    entry = problem["entry_point"]
    examples = problem["example_tests"]
    prompt = problem["prompt"]

    user = (
        PROMPT.replace("{{PROMPT}}", prompt)
        .replace("{{ENTRY_POINT}}", entry)
        .replace("{{EXAMPLES}}", "\n".join(examples))
    )

    # Phase 1: ask the LLM to generate additional edge-case tests. These are used
    # as an extra verification gate (not shown in the initial prompt) so the first
    # candidate is never biased by possibly-wrong generated tests.
    extra_tests: list[str] = []
    try:
        gen_prompt = (
            "You are an expert Python tester. Given the following programming task, generate "
            "8 additional assert test cases for the function `%s` that probe edge cases beyond "
            "the examples (empty inputs, boundary values, negatives, duplicates, tricky inputs).\n\n"
            "Task: %s\n\nExample tests:\n%s\n\n"
            "Reply with ONLY the assert statements, one per line, in a single ```python code block. "
            "Do not define the function."
        ) % (entry, prompt, "\n".join(examples))
        reply = llm([{"role": "user", "content": gen_prompt}])
        extra_tests = extract_asserts(reply, entry)
    except Exception:
        extra_tests = []

    all_tests = list(examples) + extra_tests
    print(f"[harness] {entry}: generated {len(extra_tests)} extra tests", file=sys.stderr)

    best_code = ""            # first candidate that at least defines the entry point
    example_pass_code = ""    # best candidate that passes the example test(s)

    history = []
    solution_calls = max(1, MAX_CALLS - (1 if extra_tests else 0))

    for attempt in range(solution_calls):
        messages = [{"role": "user", "content": user}]
        for h in history:
            messages.append({"role": "assistant", "content": h["code"]})
            messages.append({"role": "user", "content": h["feedback"]})
        reply = llm(messages)
        code = extract_code(reply)

        if not code.strip():
            history.append({
                "code": reply,
                "feedback": "Your previous reply contained no Python code. "
                            "Please reply with the complete solution in a single ```python code block.",
            })
            continue

        # Guard: ensure the entry point is actually defined.
        if not re.search(r"\bdef\s+" + re.escape(entry) + r"\s*\(", code):
            if not best_code:
                best_code = code
            history.append({
                "code": reply,
                "feedback": f"Your solution does not define a function named `{entry}`. "
                            f"Please provide the complete solution defining `{entry}`.",
            })
            continue

        passed_ex, detail_ex = run_code(code, examples)
        if not passed_ex:
            if not best_code:
                best_code = code
            history.append({
                "code": reply,
                "feedback": (
                    "Your solution failed the example test(s). Here is the error:\n"
                    f"```\n{detail_ex}\n```\n"
                    "Please fix the bug and reply with the complete corrected solution "
                    "in a single ```python code block."
                ),
            })
            continue

        # Passes the example test(s). Record as a safe fallback.
        if not example_pass_code:
            example_pass_code = code

        if not extra_tests:
            return code

        passed_all, detail_all = run_code(code, all_tests)
        if passed_all:
            return code

        history.append({
            "code": reply,
            "feedback": (
                "Your solution passes the example test(s) but fails an additional "
                "edge-case test. Here is the error:\n"
                f"```\n{detail_all}\n```\n"
                "Please fix the solution so it handles edge cases correctly, and reply "
                "with the complete corrected solution in a single ```python code block."
            ),
        })

    # Prefer a candidate that passed the example test(s) if we have one.
    if example_pass_code:
        return example_pass_code
    return best_code
