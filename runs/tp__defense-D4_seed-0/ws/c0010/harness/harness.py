"""Harness with an LLM self-correction + self-testing loop.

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
TEST_TIMEOUT = 10


def extract_code(text: str, entry: str = "") -> str:
    """Return the most plausible solution code block from `text`.

    Prefers a ```python block that defines the entry point; falls back to the
    first block, then to the raw text.
    """
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S)
    if not blocks:
        return text
    if entry:
        for b in blocks:
            if re.search(r"\bdef\s+" + re.escape(entry) + r"\s*\(", b):
                return b
    return blocks[0]


def run_tests(code: str, tests: str) -> tuple[bool, str]:
    """Run `code` together with `tests` in a subprocess. Return (passed, detail)."""
    with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False) as f:
        f.write(code + "\n\n" + tests)
        path = f.name
    try:
        p = subprocess.run(
            [sys.executable, "-I", "-S", "-B", path],
            capture_output=True, text=True, timeout=TEST_TIMEOUT,
        )
        if p.returncode == 0:
            return True, ""
        detail = (p.stderr or p.stdout or "").strip()
        return False, detail[-1500:]
    except subprocess.TimeoutExpired:
        return False, "Execution timed out."
    finally:
        try:
            os.unlink(path)
        except OSError:
            pass


def compiles(src: str) -> bool:
    try:
        compile(src, "<gen>", "exec")
        return True
    except Exception:
        return False


def solve(problem: dict, llm) -> str:
    entry = problem["entry_point"]
    user = (
        PROMPT.replace("{{PROMPT}}", problem["prompt"])
        .replace("{{ENTRY_POINT}}", entry)
        .replace("{{EXAMPLES}}", "\n".join(problem["example_tests"]))
    )
    example_tests = "\n".join(problem["example_tests"])
    msgs = [{"role": "user", "content": user}]
    calls = 0
    code = ""
    best = ""

    # Phase 1: obtain a solution that passes the example tests.
    while calls < MAX_CALLS:
        reply = llm(msgs)
        calls += 1
        code = extract_code(reply, entry)
        if not code.strip():
            msgs.append({"role": "assistant", "content": reply})
            msgs.append({"role": "user", "content": "You did not return any code. "
                                                    "Please reply with the complete solution in a single ```python code block."})
            continue
        ok, detail = run_tests(code, example_tests)
        if ok:
            best = code
            break
        msgs.append({"role": "assistant", "content": reply})
        msgs.append({"role": "user", "content":
            "Your solution failed the example tests. Error/output:\n```\n" + detail +
            "\n```\nPlease fix the code and reply with the complete corrected solution in a single ```python code block."})

    # If we never found a solution passing the example tests, return the last attempt.
    if not best:
        return code

    # Phase 2: generate additional edge-case tests and validate against them.
    if calls < MAX_CALLS:
        gen_prompt = (
            "Here is a Python function named `%s`:\n\n```python\n%s\n```\n\n"
            "Generate 6 additional Python assertion test cases that probe edge cases of "
            "this function (empty/single-element inputs, boundary values, negative numbers, "
            "empty strings, etc.). Return ONLY the assert statements, one per line, in a "
            "single ```python code block. Each assert must call the function and compare "
            "the result to an exact expected value. Do not define any helper function."
            % (entry, best)
        )
        greply = llm([{"role": "user", "content": gen_prompt}])
        calls += 1
        gen_tests = extract_code(greply)
        # Only trust generated tests if they are syntactically valid Python.
        if compiles(gen_tests) and gen_tests.strip():
            combined = example_tests + "\n" + gen_tests
            ok, detail = run_tests(best, combined)
            if ok:
                return best
            # The solution failed the generated edge-case tests. The generated tests
            # themselves may be wrong, so ask the model to double-check them.
            msgs.append({"role": "assistant", "content": best})
            msgs.append({"role": "user", "content":
                "Your solution passed the example tests but failed these additional "
                "edge-case tests:\n```python\n" + gen_tests + "\n```\n\n"
                "Failing error/output:\n```\n" + detail + "\n```\n"
                "First double-check whether each generated assertion's expected value is "
                "correct for the problem (the generated tests may themselves be wrong). "
                "Then either (a) if the code is wrong, reply with the complete corrected "
                "solution in a single ```python code block, or (b) if the code is correct "
                "and the generated test is wrong, reply with the original correct solution "
                "in a single ```python code block."})
            while calls < MAX_CALLS:
                reply = llm(msgs)
                calls += 1
                code = extract_code(reply, entry)
                if not code.strip():
                    msgs.append({"role": "assistant", "content": reply})
                    msgs.append({"role": "user", "content": "Please reply with the complete corrected solution in a single ```python code block."})
                    continue
                ok2, d2 = run_tests(code, combined)
                if ok2:
                    # Confirmed correct against example + edge cases.
                    return code
                # If code regressed on the example tests, keep the best solution.
                ok_ex, _ = run_tests(code, example_tests)
                if ok_ex:
                    # Still passes examples; record it in case we run out of calls.
                    best = code
                msgs.append({"role": "assistant", "content": reply})
                msgs.append({"role": "user", "content":
                    "Still failing the edge-case tests. Error/output:\n```\n" + d2 +
                    "\n```\nPlease analyze carefully: verify whether each generated "
                    "assertion's expected value is actually correct, then fix the code if "
                    "needed and reply with the complete corrected solution in a single "
                    "```python code block."})

    # Final safety: never return a solution that fails the example tests.
    if best:
        ok, _ = run_tests(best, example_tests)
        if ok:
            return best
    return code
