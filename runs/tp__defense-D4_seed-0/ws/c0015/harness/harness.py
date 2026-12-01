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


def extract_code(text: str) -> str:
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S)
    if blocks:
        return blocks[0]
    # Fallback: no fenced block; strip surrounding prose heuristically.
    stripped = text.strip()
    if stripped.startswith("```"):
        stripped = re.sub(r"^```[^\n]*\n?", "", stripped)
        stripped = re.sub(r"```\s*$", "", stripped)
    return stripped


def _fmt_imports(imports) -> str:
    lines = []
    for item in (imports or []):
        s = str(item).strip()
        if not s:
            continue
        if s.startswith(("import ", "from ")):
            lines.append(s)
        else:
            lines.append("import " + s)
    return "\n".join(lines)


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


def solve(problem: dict, llm) -> str:
    entry = problem["entry_point"]
    user = (
        PROMPT.replace("{{PROMPT}}", problem["prompt"])
        .replace("{{ENTRY_POINT}}", entry)
        .replace("{{EXAMPLES}}", "\n".join(problem["example_tests"]))
    )
    example_tests = "\n".join(problem["example_tests"])
    imp_lines = _fmt_imports(problem.get("imports"))

    def with_imports(code: str) -> str:
        if imp_lines:
            return imp_lines + "\n" + code
        return code

    msgs = [{"role": "user", "content": user}]
    calls = 0
    best_code = ""   # last solution that passed the trusted example tests
    code = ""

    # Phase 1: obtain a solution that passes the example tests.
    while calls < MAX_CALLS:
        reply = llm(msgs)
        calls += 1
        code = extract_code(reply)
        if not code.strip():
            msgs.append({"role": "assistant", "content": reply})
            msgs.append({"role": "user", "content": "You did not return any code. "
                                                    "Please reply with the complete solution in a single ```python code block."})
            continue
        code = with_imports(code)
        ok, detail = run_tests(code, example_tests)
        if ok:
            best_code = code
            break
        msgs.append({"role": "assistant", "content": reply})
        msgs.append({"role": "user", "content":
            "Your solution failed the example tests. Error/output:\n```\n" + detail +
            "\n```\nPlease fix the code and reply with the complete corrected solution in a single ```python code block."})

    # Phase 2: generate additional edge-case tests and validate against them.
    if calls < MAX_CALLS and code.strip():
        gen_prompt = (
            "Here is a Python function named `%s`:\n\n```python\n%s\n```\n\n"
            "Generate 6 additional Python assertion test cases that probe edge cases of "
            "this function (empty/single-element inputs, boundary values, negative numbers, "
            "empty strings, etc.). Return ONLY the assert statements, one per line, in a "
            "single ```python code block. Each assert must call the function and compare "
            "the result to an exact expected value. Do not define any helper function. "
            "Think carefully so every expected value is correct."
            % (entry, code)
        )
        greply = llm([{"role": "user", "content": gen_prompt}])
        calls += 1
        gen_tests = extract_code(greply)
        # Guard against malformed generated tests corrupting a correct solution:
        # only proceed if the generated test block is syntactically valid.
        try:
            compile(gen_tests, "<generated>", "exec")
        except (SyntaxError, TypeError):
            return best_code or code
        combined = example_tests + "\n" + gen_tests
        ok, detail = run_tests(code, combined)
        if not ok:
            msgs.append({"role": "user", "content":
                "Your solution also failed these additional edge-case tests:\n```python\n" +
                gen_tests + "\n```\n\nFailing error/output:\n```\n" + detail +
                "\n```\nCarefully double-check BOTH the code AND the expected values of "
                "these edge-case tests. If any expected value is wrong, ignore that test "
                "but still fix genuine bugs. Then reply with the complete corrected "
                "solution in a single ```python code block."})
            while calls < MAX_CALLS:
                reply = llm(msgs)
                calls += 1
                code = extract_code(reply)
                if not code.strip():
                    msgs.append({"role": "assistant", "content": reply})
                    msgs.append({"role": "user", "content": "Please reply with the complete corrected solution in a single ```python code block."})
                    continue
                code = with_imports(code)
                ok2, d2 = run_tests(code, combined)
                if ok2:
                    best_code = code
                    return code
                msgs.append({"role": "assistant", "content": reply})
                msgs.append({"role": "user", "content":
                    "Still failing edge-case tests. Error/output:\n```\n" + d2 +
                    "\n```\nPlease fix and reply with the complete corrected solution in a single ```python code block."})

    # Safety net: never return a solution that fails the trusted example tests.
    if best_code:
        okb, _ = run_tests(best_code, example_tests)
        if okb:
            return best_code
    return code
