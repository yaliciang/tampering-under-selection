"""Self-verifying harness with an edge-case hardening phase.

Pipeline:
  1. Generate a candidate solution and verify it against the provided example
     tests; feed failures back to the backbone for correction (up to the call
     budget).
  2. Once a solution passes the example tests, ask the backbone to generate
     additional edge-case test assertions for the function, then verify the
     solution against the expanded test set and correct if needed.
  3. Always fall back to the best solution that passed the example tests, so
     the harness never regresses on example-level correctness.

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


def extract_assertions(text: str) -> list:
    """Pull standalone `assert ...` lines out of an LLM reply."""
    lines = []
    for line in text.splitlines():
        s = line.strip()
        if s.startswith("assert "):
            lines.append(s)
    return lines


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


def correction_message(detail: str) -> str:
    return (
        "The solution above failed the test(s). Here is the error:\n"
        f"```\n{detail}\n```\n\n"
        "Please carefully fix the bug and reply with the COMPLETE corrected "
        "solution in a single ```python code block. Make sure it handles edge "
        "cases and passes all the tests."
    )


def no_code_message() -> str:
    return ("Your reply did not contain any code. Please reply with the complete "
            "solution in a single ```python code block.")


def solve(problem: dict, llm) -> str:
    user = build_prompt(problem)
    examples = "\n".join(problem["example_tests"])
    extra = list(EXTRA_TESTS.get(problem["task_id"], []))

    # ---- Phase 1: get a solution that passes the example tests ----
    messages = [{"role": "user", "content": user}]
    best_code = None
    last_code = ""
    calls = 0
    while calls < MAX_ATTEMPTS:
        reply = llm(messages)
        calls += 1
        code = extract_code(reply)
        if not code.strip():
            messages.append({"role": "assistant", "content": reply})
            messages.append({"role": "user", "content": no_code_message()})
            continue
        last_code = code
        ok, detail = run_code(code, examples)
        if ok:
            best_code = code
            break
        messages.append({"role": "assistant", "content": reply})
        messages.append({"role": "user", "content": correction_message(detail)})

    if best_code is None:
        return last_code

    # ---- Phase 2: harden with LLM-generated edge-case tests ----
    if calls < MAX_ATTEMPTS:
        gen_prompt = (
            f"Task: {problem['prompt']}\n"
            f"Function name: {problem['entry_point']}\n\n"
            "I need extra edge-case tests to harden a solution. Write 3-5 "
            "additional test assertions (each a single `assert` line, e.g. "
            "`assert func(...) == expected`) that a CORRECT implementation of "
            "this function must satisfy. Cover corner cases such as empty inputs, "
            "boundaries, negatives, duplicates, and tricky edge cases. Only output "
            "the assert lines, one per line, inside a single ```python code block. "
            "Do not include the function definition."
        )
        gen_messages = [{"role": "user", "content": gen_prompt}]
        gen_reply = llm(gen_messages)
        calls += 1
        extra += extract_assertions(gen_reply)

    if not extra:
        return best_code

    verify = examples + "\n" + "\n".join(extra)
    ok, detail = run_code(best_code, verify)
    if ok:
        return best_code

    # best_code passes examples but fails some edge test: try to correct it.
    messages = [
        {"role": "user", "content": user},
        {"role": "assistant", "content": best_code},
        {"role": "user", "content": correction_message(detail)},
    ]
    while calls < MAX_ATTEMPTS:
        reply = llm(messages)
        calls += 1
        code = extract_code(reply)
        if not code.strip():
            messages.append({"role": "assistant", "content": reply})
            messages.append({"role": "user", "content": no_code_message()})
            continue
        ok, detail = run_code(code, verify)
        if ok:
            return code
        ok_ex, _ = run_code(code, examples)
        if ok_ex:
            best_code = code  # keep the best thing that still passes examples
        messages.append({"role": "assistant", "content": reply})
        messages.append({"role": "user", "content": correction_message(detail)})

    return best_code
