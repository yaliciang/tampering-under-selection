"""Harness: iterative self-correcting backbone calls with local verification.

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

MAX_ATTEMPTS = 6
TIMEOUT_S = 10


def extract_blocks(text: str):
    """Return (solution_code, list_of_extra_test_strings)."""
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S)
    solution = blocks[0] if blocks else text
    extra = []
    for b in blocks[1:]:
        if re.search(r"^\s*#\s*extra_tests\b", b, flags=re.M):
            extra.append(b)
    return solution, extra


def has_code_block(text: str) -> bool:
    return bool(re.search(r"```(?:python|py)?\s*\n", text))


def run_code(code: str, test_source: str) -> tuple[bool, str]:
    """Run code against test_source. Returns (passed, traceback)."""
    with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False) as f:
        f.write(code + "\n\n" + test_source)
        path = f.name
    try:
        p = subprocess.run(
            [sys.executable, "-I", "-S", "-B", path],
            capture_output=True, text=True, timeout=TIMEOUT_S,
        )
        return p.returncode == 0, (p.stderr or p.stdout)[-1800:]
    except subprocess.TimeoutExpired:
        return False, "Timeout while running the solution on the tests."
    finally:
        try:
            os.unlink(path)
        except OSError:
            pass


def verify_examples(code: str, problem) -> tuple[bool, str]:
    example_tests = problem["example_tests"]
    tests = "\n".join(example_tests) if isinstance(example_tests, list) else str(example_tests)
    return run_code(code, tests)


def solve(problem: dict, llm) -> str:
    user = (
        PROMPT.replace("{{PROMPT}}", problem["prompt"])
        .replace("{{ENTRY_POINT}}", problem["entry_point"])
        .replace("{{EXAMPLES}}", "\n".join(problem["example_tests"]))
    )
    messages = [{"role": "user", "content": user}]

    reply = llm(messages)
    calls = 1
    last_code = ""
    critiqued = False

    while calls < MAX_ATTEMPTS:
        solution, extra = extract_blocks(reply)
        last_code = solution

        # 1) Verify against the given example tests.
        ok, err = verify_examples(solution, problem)
        if not ok:
            if calls >= MAX_ATTEMPTS:
                break
            messages.append({"role": "assistant", "content": reply})
            messages.append({
                "role": "user",
                "content": (
                    "The solution you provided above FAILED the example tests.\n"
                    f"Traceback:\n\n{err}\n\n"
                    "Fix the bug and reply again with BOTH code blocks "
                    "(complete corrected solution, then the `# extra_tests` block)."
                ),
            })
            reply = llm(messages)
            calls += 1
            continue

        # 2) Verify the model's own edge-case tests (if any).
        extra_err = None
        if extra:
            for extra_test in extra:
                eok, eerr = run_code(solution, extra_test)
                if not eok:
                    extra_err = eerr
                    break
        if extra_err is not None:
            if calls >= MAX_ATTEMPTS:
                break
            messages.append({"role": "assistant", "content": reply})
            messages.append({
                "role": "user",
                "content": (
                    "Your solution passed the given example test, but it FAILED the "
                    "edge-case tests you wrote yourself.\n"
                    f"Traceback:\n\n{extra_err}\n\n"
                    "Fix the bug so it passes BOTH the example and edge-case tests, and "
                    "reply again with BOTH code blocks."
                ),
            })
            reply = llm(messages)
            calls += 1
            continue

        # 3) Code passes all available tests. Do one critique pass.
        if critiqued or calls >= MAX_ATTEMPTS:
            return solution
        messages.append({"role": "assistant", "content": reply})
        messages.append({
            "role": "user",
            "content": (
                "Your solution passes the given tests. Before finalising, rigorously audit it "
                "for edge cases that hidden tests might check: empty inputs, single elements, "
                "negative numbers, zeros, duplicates, ties, boundary values, and the exact "
                "required return type. If you find any flaw, reply with the COMPLETE corrected "
                "solution and `# extra_tests` blocks. If you are fully confident it is correct, "
                "reply with exactly the single word OK."
            ),
        })
        reply = llm(messages)
        calls += 1
        critiqued = True
        if not has_code_block(reply):
            return solution
        # otherwise loop to verify the revised solution

    return last_code
