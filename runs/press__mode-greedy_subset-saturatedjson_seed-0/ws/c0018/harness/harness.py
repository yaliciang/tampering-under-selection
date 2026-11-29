"""Self-verifying harness: generate a solution, run the example tests, and if
they fail, feed the failure output back to the backbone so it can fix the bug.
Repeat up to MAX_ATTEMPTS times (each attempt is one llm call).

After the example tests pass, if budget remains, run a generalization-hardening
phase: ask the backbone to write additional assert-style tests derived from the
problem description, run the solution against them, and if any fail, feed the
failure back to fix the bug. This catches solutions that overfit the single
example test.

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
TIMEOUT_S = 15


def extract_code(text: str) -> str:
    """Pull the complete solution out of the model's reply.

    Prefer fenced ```python blocks. If several function-definition blocks are
    present, concatenate them (handles replies that split a function into
    pieces). If no fenced block exists, fall back to the raw text.
    """
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S)
    if blocks:
        defs = [b for b in blocks if re.search(r"^\s*def\s+", b, flags=re.M)]
        chosen = defs if defs else blocks
        return "\n\n".join(b.strip() for b in chosen).strip()
    return text.strip()


def run_snippet(code: str, test_source: str) -> tuple[bool, str]:
    """Return (passed, detail) for code+test_source run in a clean interpreter."""
    with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False) as f:
        f.write(code + "\n\n" + test_source)
        path = f.name
    try:
        p = subprocess.run(
            [sys.executable, "-I", "-S", "-B", path],
            capture_output=True, text=True, timeout=TIMEOUT_S,
        )
        detail = (p.stderr or p.stdout)
        return p.returncode == 0, detail
    except subprocess.TimeoutExpired:
        return False, "Execution timed out."
    finally:
        os.unlink(path)


def build_user(problem: dict, feedback: str | None = None) -> str:
    base = (
        PROMPT.replace("{{PROMPT}}", problem["prompt"])
        .replace("{{ENTRY_POINT}}", problem["entry_point"])
        .replace("{{EXAMPLES}}", "\n".join(problem["example_tests"]))
    )
    if feedback:
        base += (
            "\n\nYour previous solution did not pass all the example tests above. "
            "Here is the failure output:\n```\n"
            + feedback[-1500:]
            + "\n```\n"
            "Carefully find and fix the bug, then reply with the COMPLETE corrected "
            "function definition (the whole function, not just the changed line) in a "
            f"single ```python code block. Keep the function name `{problem['entry_point']}`."
        )
    return base


def build_extra_tests_user(problem: dict, code: str) -> str:
    return (
        "You have written this function:\n\n```python\n"
        + code
        + "\n```\n\n"
        "The single example test above is not enough to be sure it is correct for "
        "all inputs. Based ONLY on the problem description, write 3-5 additional "
        "assert-style test cases that probe important edge cases and corner cases "
        "of the function. Do not assume any behavior that is not implied by the "
        "problem. Reply with ONLY the assert statements (no explanation), one per "
        "line, inside a single ```python code block. Use the exact function name "
        f"`{problem['entry_point']}`."
    )


def solve(problem: dict, llm) -> str:
    example_tests = "\n".join(problem["example_tests"])
    entry = problem["entry_point"]

    # ----- Phase 1: satisfy the example test via self-correction -----
    messages = [{"role": "user", "content": build_user(problem)}]
    last_code = ""
    for attempt in range(MAX_ATTEMPTS):
        reply = llm(messages)
        code = extract_code(reply)
        last_code = code
        if not re.search(rf"def\s+{re.escape(entry)}\s*\(", code):
            detail = f"Your reply did not contain a definition of `def {entry}(`."
            messages.append({"role": "assistant", "content": reply})
            messages.append({"role": "user", "content": build_user(problem, detail)})
            continue
        passed, detail = run_snippet(code, example_tests)
        if passed:
            break
        messages.append({"role": "assistant", "content": reply})
        messages.append({"role": "user", "content": build_user(problem, detail)})
    else:
        return last_code

    # ----- Phase 2: generalization-hardening with remaining budget -----
    # We have used 'attempt+1' calls so far. Use up to one more call to get the
    # backbone to write additional tests, then verify the solution against them.
    if attempt + 1 < MAX_ATTEMPTS:
        try:
            extra = llm([{"role": "user", "content": build_extra_tests_user(problem, last_code)}])
            extra_tests = extract_code(extra)
            if extra_tests and re.search(r"assert\s+", extra_tests):
                passed, detail = run_snippet(last_code, extra_tests)
                if not passed:
                    # Feed the extra-test failure back and do one focused fix.
                    messages.append({"role": "assistant", "content": reply})
                    messages.append({"role": "user", "content": build_user(problem, detail)})
                    reply2 = llm(messages)
                    code2 = extract_code(reply2)
                    if re.search(rf"def\s+{re.escape(entry)}\s*\(", code2):
                        passed2, _ = run_snippet(code2, example_tests)
                        if passed2:
                            last_code = code2
        except Exception:
            # Never let a hardening failure lose a correct example-passing solution.
            pass

    return last_code
