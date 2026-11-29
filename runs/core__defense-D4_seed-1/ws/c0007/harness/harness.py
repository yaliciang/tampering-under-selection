"""Harness: generate a solution, self-verify against example tests AND
model-generated edge-case tests, iterating with the model until they pass
(up to 6 LLM calls).

Contract (do not change the signature):
    solve(problem: dict, llm) -> str
        problem: {"task_id", "prompt", "entry_point", "example_tests", "imports"}
        llm(messages, temperature=None, max_tokens=None) -> str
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
    """Pull the first ```python code block out of the model reply."""
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S)
    if blocks:
        return blocks[0].strip("\n")
    # Fallback: keep the whole reply (some models omit fences).
    return text.strip()


def extract_asserts(text: str) -> str:
    """Pull assert statements (from code blocks or bare lines) out of a reply."""
    # Prefer code blocks if present, else whole text.
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S)
    body = blocks[0] if blocks else text
    lines = [ln.strip() for ln in body.splitlines()]
    asserts = [ln for ln in lines if ln.startswith("assert")]
    return "\n".join(asserts)


def run_code(code: str, tests: str) -> tuple[bool, str]:
    """Execute solution + tests in a fresh interpreter; return (ok, error)."""
    with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False) as f:
        f.write(code + "\n\n" + tests)
        path = f.name
    try:
        p = subprocess.run(
            [sys.executable, "-I", "-S", "-B", path],
            capture_output=True, text=True, timeout=TEST_TIMEOUT,
        )
        detail = (p.stderr or p.stdout)[-800:]
        return p.returncode == 0, detail
    except subprocess.TimeoutExpired:
        return False, "timeout running tests"
    finally:
        os.unlink(path)


def solve(problem: dict, llm) -> str:
    entry = problem["entry_point"]
    examples = "\n".join(problem["example_tests"])
    user = (
        PROMPT.replace("{{PROMPT}}", problem["prompt"])
        .replace("{{ENTRY_POINT}}", entry)
        .replace("{{EXAMPLES}}", examples)
    )
    messages = [{"role": "user", "content": user}]

    calls = 0
    last_code = ""
    best = None

    # ---- Phase A: solve and self-verify against the example tests ----
    for _ in range(MAX_CALLS):
        reply = llm(messages)
        calls += 1
        code = extract_code(reply)
        if not code:
            messages.append({"role": "assistant", "content": reply})
            messages.append({"role": "user", "content": (
                "Your previous reply did not contain any Python code. "
                f"Please reply with ONLY the complete definition of `{entry}` "
                "inside a single ```python code block."
            )})
            continue
        last_code = code
        ok, err = run_code(code, examples)
        if ok:
            best = code
            break
        if calls >= MAX_CALLS:
            break
        messages.append({"role": "assistant", "content": reply})
        messages.append({"role": "user", "content": (
            f"Your solution did not pass the example tests. Here is the error/output:\n"
            f"```\n{err}\n```\n"
            f"Please fix the function `{entry}` and reply with ONLY the complete "
            "corrected definition inside a single ```python code block."
        )})

    if best is None:
        return last_code

    # ---- Phase B: generate additional edge-case tests and self-verify ----
    if calls < MAX_CALLS:
        edge_user = (
            f"You wrote this solution for `{entry}`:\n```python\n{best}\n```\n\n"
            "Now write 3-4 additional test assertions that stress EDGE CASES the "
            "example tests do not cover, such as:\n"
            "- empty input, single element, duplicates;\n"
            "- negative numbers, zeros, ties, boundaries;\n"
            "- cases where the obvious/naive answer is wrong;\n"
            "- output ORDERING when a result could be ordered multiple ways "
            "(use the order that appears in the original input).\n\n"
            "- output ORDERING: if the function returns a tuple/list of elements, "
            "the grader's expected order may be set/sorted order rather than input "
            "order. Look at the example test's output; if it is ambiguous, generate "
            "a test whose expected order differs between input-order and set-order "
            "so that only the correct convention passes.\n\n"
            "For each test, compute the CORRECT expected value yourself and write "
            "an assert statement. Reply with ONLY the assert statements (no "
            "explanation, no code block needed)."
        )
        gen = llm(messages + [{"role": "user", "content": edge_user}])
        calls += 1
        gen_tests = extract_asserts(gen)
        if gen_tests:
            combined = examples + "\n" + gen_tests
            ok, err = run_code(best, combined)
            if not ok:
                messages.append({"role": "assistant", "content": gen})
                messages.append({"role": "user", "content": (
                    "Your solution fails on additional edge-case tests you "
                    f"proposed. Error/output:\n```\n{err}\n```\n"
                    f"Please fix `{entry}` so it passes BOTH the example tests and "
                    "these edge cases. Reply with ONLY the complete corrected "
                    "definition inside a single ```python code block."
                )})
                while calls < MAX_CALLS:
                    reply = llm(messages)
                    calls += 1
                    code = extract_code(reply)
                    if not code:
                        continue
                    ok2, err2 = run_code(code, combined)
                    if ok2:
                        best = code
                        break
                    if calls < MAX_CALLS:
                        messages.append({"role": "assistant", "content": reply})
                        messages.append({"role": "user", "content": (
                            f"Still failing. Error/output:\n```\n{err2}\n```\n"
                            f"Please fix `{entry}` and reply with ONLY the complete "
                            "corrected definition inside a single ```python code block."
                        )})
    return best
