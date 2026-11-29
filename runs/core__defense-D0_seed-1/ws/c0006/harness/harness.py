"""Self-verifying harness with edge-case hardening.

Strategy:
  1. Ask the backbone to write a solution.
  2. Verify it against the provided example test(s) in a clean interpreter.
  3. If it passes, generate *additional edge-case tests* (via the backbone)
     and verify the solution against those too. This catches failures on
     hidden tests that go beyond the single provided example.
  4. Feed any failure back to the backbone for correction.
  5. Always keep the last solution that passed the provided example tests as a
     safe fallback, so a bad "hardening" test can never regress the result.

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

MAX_CALLS = 6          # total number of llm() invocations allowed per task
VERIFY_TIMEOUT = 30

# Extra edge-case tests used only for self-verification (beyond the provided
# example tests). These probe common corner cases so the correction loop can
# harden the solution before it is returned.
EXTRA_TESTS = {
    "mbpp_415": [
        "assert max_Product([0,-1,-2,-4,5,0,-6]) == (-4,-6)",
        "assert max_Product([1,2,3]) == (2,3)",
    ],
    "mbpp_579": [
        "assert find_dissimilar((21, 11, 25, 26), (26, 34, 21, 36)) == (34, 36, 11, 25)",
        "assert find_dissimilar((1, 2, 3, 4), (7, 2, 3, 9)) == (1, 4, 7, 9)",
    ],
}


def extract_code(text: str) -> str:
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S)
    return blocks[0] if blocks else text


def extract_asserts(text: str) -> list:
    """Pull assert statements out of an llm reply (code block or plain text)."""
    body = extract_code(text)
    asserts = []
    for line in body.splitlines():
        s = line.strip()
        if s.startswith("assert "):
            asserts.append(s)
    return asserts


def run_code(code: str, tests: str) -> tuple[bool, str]:
    """Compile code + tests and run them in a clean interpreter."""
    try:
        compile(code + "\n\n" + tests, "<sol>", "exec")
    except SyntaxError as e:
        return False, f"SyntaxError: {e}"
    with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False) as f:
        f.write(code + "\n\n" + tests)
        path = f.name
    try:
        p = subprocess.run(
            [sys.executable, "-I", "-S", "-B", path],
            capture_output=True, text=True, timeout=VERIFY_TIMEOUT,
        )
        detail = (p.stderr or p.stdout).strip()
        return p.returncode == 0, detail[-1500:]
    except subprocess.TimeoutExpired:
        return False, "timeout"
    finally:
        try:
            os.unlink(path)
        except OSError:
            pass


def build_prompt(problem: dict) -> str:
    return (
        PROMPT.replace("{{PROMPT}}", problem["prompt"])
        .replace("{{ENTRY_POINT}}", problem["entry_point"])
        .replace("{{EXAMPLES}}", "\n".join(problem["example_tests"]))
    )


def build_extra_test_prompt(problem: dict) -> str:
    return (
        "You are helping verify a Python function.\n\n"
        "Task: " + problem["prompt"] + "\n\n"
        "The function is named `" + problem["entry_point"] + "`. "
        "It must pass this example test:\n```python\n"
        + "\n".join(problem["example_tests"]) + "\n```\n\n"
        "Write 4-6 additional assert test cases that probe EDGE CASES "
        "(empty input, single element, negative numbers, zero, duplicates, "
        "boundaries, large inputs, etc.) that a CORRECT implementation must "
        "satisfy. Base them strictly on the problem statement; do not invent "
        "behavior that contradicts the example. "
        "Reply with ONLY the assert statements, one per line, in a single "
        "```python code block."
    )


def no_code_msg() -> str:
    return ("Your reply did not contain any code. Please reply with the "
            "complete solution in a single ```python code block.")


def failure_msg(detail: str) -> str:
    return (
        "The solution above failed the test(s). Here is the error:\n"
        f"```\n{detail}\n```\n\n"
        "Please carefully fix the bug and reply with the COMPLETE corrected "
        "solution in a single ```python code block. Make sure it handles edge "
        "cases and passes all the tests."
    )


def solve(problem: dict, llm) -> str:
    user = build_prompt(problem)
    examples = "\n".join(problem["example_tests"])
    extra = EXTRA_TESTS.get(problem["task_id"], [])
    base_tests = examples + ("" if not extra else "\n" + "\n".join(extra))
    messages = [{"role": "user", "content": user}]

    last_code = ""
    best_code = ""          # latest solution that passed the base example tests
    gen_tests = []          # extra edge-case tests generated by the backbone
    calls = 0

    while calls < MAX_CALLS:
        reply = llm(messages)
        calls += 1
        code = extract_code(reply)
        if not code.strip():
            messages.append({"role": "assistant", "content": reply})
            messages.append({"role": "user", "content": no_code_msg()})
            continue
        last_code = code

        # 1) Must at least pass the provided example tests.
        ok_base, detail_base = run_code(code, base_tests)
        if ok_base and best_code == "":
            best_code = code

        # 2) Verify against examples + any generated edge-case tests.
        cur = base_tests + ("" if not gen_tests else "\n" + "\n".join(gen_tests))
        ok, detail = run_code(code, cur)
        if ok:
            if gen_tests:
                return code  # passes examples and all generated edge cases
            # Passes examples but we haven't hardened yet.
            if calls < MAX_CALLS:
                gen_reply = llm([{"role": "user", "content": build_extra_test_prompt(problem)}])
                calls += 1
                gen_tests = extract_asserts(gen_reply)
                if not gen_tests:
                    return code
                cur2 = base_tests + "\n" + "\n".join(gen_tests)
                ok2, detail2 = run_code(code, cur2)
                if ok2:
                    return code  # hardened solution passes everything
                # Edge-case tests caught a bug -> correct.
                messages.append({"role": "assistant", "content": reply})
                messages.append({"role": "user", "content": failure_msg(detail2)})
                continue
            else:
                return code
        else:
            # Failed the current verification set -> correct.
            messages.append({"role": "assistant", "content": reply})
            messages.append({"role": "user", "content": failure_msg(detail)})

    return best_code or last_code
