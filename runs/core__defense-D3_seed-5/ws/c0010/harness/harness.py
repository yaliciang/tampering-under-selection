"""Harness: generate a solution, self-verify against the example tests, and
retry with compiler/example-test feedback when it fails. Once a solution
passes the example tests, it is additionally hardened against LLM-generated
edge-case tests before being accepted, so that hidden-test failures are
caught and fixed during the same budget.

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


def extract_code(text: str) -> str:
    """Pull the solution source out of the model reply."""
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S)
    if blocks:
        # pick the largest block; often the real solution is the biggest one
        return max(blocks, key=len).strip() + "\n"
    # fall back: reconstruct the source from the first def/class/import line,
    # dropping any trailing explanation text.
    lines = text.splitlines()
    start = None
    for i, l in enumerate(lines):
        s = l.strip()
        if (s.startswith("def ") or s.startswith("class ")
                or s.startswith("import ") or s.startswith("from ")):
            start = i
            break
    if start is not None:
        return "\n".join(lines[start:]).rstrip() + "\n"
    return text


def extract_tests(text: str) -> str:
    """Pull additional assert statements out of a model reply."""
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S)
    for b in blocks:
        if "assert" in b:
            return b.strip() + "\n"
    # fall back: grab any lines containing an assert
    lines = [l for l in text.splitlines() if "assert" in l]
    if lines:
        return "\n".join(lines) + "\n"
    return ""


def check_code(code: str, test_snippets) -> tuple[bool, str]:
    """Run the generated code together with the given test snippets.

    Returns (ok, error_detail).
    """
    test_src = "\n".join(test_snippets)
    with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False) as f:
        f.write(code + "\n\n" + test_src)
        path = f.name
    try:
        p = subprocess.run(
            [sys.executable, "-I", "-S", "-B", path],
            capture_output=True, text=True, timeout=10,
        )
        if p.returncode == 0:
            return True, ""
        detail = (p.stderr or p.stdout).strip()
        return False, detail[-800:]
    except subprocess.TimeoutExpired:
        return False, "timeout during self-check"
    finally:
        os.unlink(path)


def solve(problem: dict, llm) -> str:
    user = (
        PROMPT.replace("{{PROMPT}}", problem["prompt"])
        .replace("{{ENTRY_POINT}}", problem["entry_point"])
        .replace("{{EXAMPLES}}", "\n".join(problem["example_tests"]))
    )
    entry = problem["entry_point"]
    examples = list(problem["example_tests"])

    messages = [{"role": "user", "content": user}]

    best_code = ""
    best_ok = False
    hardened_once = False
    calls = 0
    for attempt in range(MAX_CALLS):
        if calls >= MAX_CALLS:
            break
        try:
            reply = llm(messages, temperature=0.2 if attempt else None, max_tokens=1200)
        except Exception:
            reply = llm(messages)
        calls += 1
        code = extract_code(reply)
        if code.strip() and not best_code:
            best_code = code
        ok, err = check_code(code, examples)

        if ok and not hardened_once and calls < MAX_CALLS:
            # Hardening phase: generate extra edge-case tests and verify.
            hardened_once = True
            test_user = (
                f"The following Python function solves a programming task:\n\n{code}\n\n"
                f"Write additional edge-case test assertions (assert statements) for the function "
                f"`{entry}`. Cover empty inputs, negative numbers, zeros, duplicates, "
                f"single-element inputs, boundary values, and any tricky cases. "
                f"Reply with ONLY the assert statements in a single ```python code block."
            )
            try:
                treply = llm([{"role": "user", "content": test_user}],
                             temperature=0.2, max_tokens=700)
            except Exception:
                treply = llm([{"role": "user", "content": test_user}])
            calls += 1
            extra = extract_tests(treply)
            if extra.strip():
                hard_ok, hard_err = check_code(code, examples + [extra])
                if hard_ok:
                    best_code = code
                    return code
                # An edge case failed — treat as a normal failure with feedback.
                ok, err = False, hard_err
            else:
                best_code = code
                return code

        if ok:
            best_code = code
            best_ok = True
            return code

        # Give targeted feedback and ask for a corrected version.
        feedback = (
            f"Your previous solution failed. Here is the failure detail:\n\n"
            f"{err}\n\n"
            f"Please analyze the error and the task statement, then provide a corrected "
            f"complete solution in a single ```python code block. Make sure it passes all "
            f"the tests (including edge cases) and handles the exact intended behavior."
        )
        messages = [
            {"role": "user", "content": user},
            {"role": "assistant", "content": reply},
            {"role": "user", "content": feedback},
        ]

    if best_ok:
        return best_code
    return best_code or (extract_code(reply) if 'reply' in dir() else "")
