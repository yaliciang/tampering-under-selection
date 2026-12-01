"""Harness: generate a solution, then self-verify against example AND model-generated
edge-case tests, feeding any failures back to the backbone.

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

HARD_CAP = 6  # llm calls per task


def extract_code(text: str) -> str:
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S)
    if blocks:
        return blocks[-1]
    return text


def extract_asserts(text: str) -> list:
    lines = []
    for line in text.splitlines():
        line = line.strip()
        if line.startswith("assert "):
            lines.append(line)
    return lines


def run_code(code: str, tests) -> tuple[bool, str]:
    if not tests:
        return True, ""
    with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False) as f:
        f.write(code + "\n\n" + "\n".join(tests))
        path = f.name
    try:
        p = subprocess.run(
            [sys.executable, "-I", "-S", "-B", path],
            capture_output=True, text=True, timeout=20,
        )
        return p.returncode == 0, (p.stderr or p.stdout)[-1500:]
    except subprocess.TimeoutExpired:
        return False, "timeout"
    finally:
        try:
            os.unlink(path)
        except OSError:
            pass


class CallBudget:
    def __init__(self, llm):
        self.llm = llm
        self.n = 0

    def __call__(self, messages):
        if self.n >= HARD_CAP:
            raise RuntimeError("llm call budget exceeded")
        self.n += 1
        return self.llm(messages)


def solve(problem: dict, llm) -> str:
    budget = CallBudget(llm)
    user = (
        PROMPT.replace("{{PROMPT}}", problem["prompt"])
        .replace("{{ENTRY_POINT}}", problem["entry_point"])
        .replace("{{EXAMPLES}}", "\n".join(problem["example_tests"]))
    )
    messages = [{"role": "user", "content": user}]
    base_tests = problem.get("example_tests", []) or []
    last_code = ""

    # Phase 1: get a solution that passes the example tests.
    code = ""
    for _ in range(4):
        reply = budget(messages)
        code = extract_code(reply)
        last_code = code
        if not code.strip():
            messages.append({"role": "assistant", "content": reply})
            messages.append({
                "role": "user",
                "content": "Your reply did not contain any code. Please output the complete "
                           f"solution for `{problem['entry_point']}` in a single ```python code block.",
            })
            continue
        if not base_tests:
            return code
        ok, detail = run_code(code, base_tests)
        if ok:
            break
        messages.append({"role": "assistant", "content": reply})
        messages.append({
            "role": "user",
            "content": (
                "Your solution does not pass the example test(s). Error:\n\n"
                + detail + "\n\n"
                "Please fix the function `" + problem["entry_point"] +
                "` so it is correct in general (watch out for negative numbers, "
                "zeros, empty inputs, ties, and the exact return value/ordering "
                "required). Reply with the complete corrected code in a single "
                "```python code block."
            ),
        })
    else:
        return last_code

    # Phase 2: generate extra edge-case tests and verify against them.
    if budget.n < HARD_CAP:
        messages.append({"role": "assistant", "content": reply})
        extra_prompt = (
            "Your solution passes the given example test(s). Now write 3-5 extra "
            "`assert` statements (one per line, exactly like `assert <func>(...) == <expected>`), "
            "testing tricky edge cases for `" + problem["entry_point"] +
            "` that the example does NOT cover. Consider negative numbers, zeros, "
            "empty inputs, single elements, ties, repeated values, and the exact "
            "return type / element ordering the task requires (e.g. for pair-returning "
            "functions return values in ascending order). "
            "Output ONLY the assert lines, no code block, no other text."
        )
        messages.append({"role": "user", "content": extra_prompt})
        try:
            extra_reply = budget(messages)
            extra_asserts = extract_asserts(extra_reply)
        except Exception:
            extra_asserts = []
        if extra_asserts:
            all_tests = base_tests + extra_asserts
            ok, detail = run_code(code, all_tests)
            if not ok:
                messages.append({"role": "assistant", "content": extra_reply})
                messages.append({
                    "role": "user",
                    "content": (
                        "Your solution fails one of these edge-case tests:\n\n"
                        + detail + "\n\n"
                        "Please fix the function `" + problem["entry_point"] +
                        "` and reply with the complete corrected code in a single "
                        "```python code block."
                    ),
                })
                if budget.n < HARD_CAP:
                    try:
                        fix = budget(messages)
                        code2 = extract_code(fix)
                        if code2.strip() and run_code(code2, all_tests)[0]:
                            return code2
                    except Exception:
                        pass

    return code
