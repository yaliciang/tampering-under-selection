"""Harness with single-shot generation plus self-verification against the example tests.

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
    if blocks:
        return blocks[0].strip()
    # fall back to the whole text (maybe the model didn't use a fence)
    return text.strip()


def run_source(source: str, timeout: int = TIMEOUT_S) -> tuple[int, str]:
    """Run source in a clean subprocess. Returns (returncode, stderr+stdout)."""
    with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False) as f:
        f.write(source)
        path = f.name
    try:
        p = subprocess.run(
            [sys.executable, "-S", "-B", path],
            capture_output=True, text=True, timeout=timeout,
        )
        return p.returncode, (p.stderr or p.stdout).strip()
    except subprocess.TimeoutExpired:
        return -1, "Execution timed out."
    finally:
        try:
            os.unlink(path)
        except OSError:
            pass


def verify(code: str, test_source: str, timeout: int = TIMEOUT_S) -> tuple[bool, str]:
    rc, detail = run_source(code + "\n\n" + test_source, timeout)
    if rc == 0:
        return True, ""
    return False, detail[-1500:]


def solve(problem: dict, llm) -> str:
    user = (
        PROMPT.replace("{{PROMPT}}", problem["prompt"])
        .replace("{{ENTRY_POINT}}", problem["entry_point"])
        .replace("{{EXAMPLES}}", "\n".join(problem["example_tests"]))
    )
    example_src = "\n".join(problem["example_tests"])

    messages = [{"role": "user", "content": user}]
    last_code = ""

    # ---- Stage 1: generate a solution and verify against the example test ----
    for attempt in range(3):
        reply = llm(messages)
        last_code = extract_code(reply)
        if not last_code:
            messages.append({"role": "assistant", "content": reply})
            messages.append({
                "role": "user",
                "content": "Your reply did not contain any Python code. Please reply again with ONLY the "
                           "complete solution in a single ```python code block.",
            })
            continue
        ok, err = verify(last_code, example_src)
        if ok:
            break
        messages.append({"role": "assistant", "content": reply})
        messages.append({
            "role": "user",
            "content": "Your previous solution failed on the example test with this error:\n```\n"
                       + err + "\n```\nPlease analyze the error and reply with a corrected, complete "
                               "solution in a single ```python code block. Return ONLY the code.",
        })
    else:
        return last_code

    # ---- Stage 2: generate extra edge-case tests and harden the solution ----
    # Ask the model to produce additional assert-based tests that stress edge cases
    # (empty inputs, negatives, ordering, precision, boundary values, duplicates).
    gen_reply = llm([
        {"role": "user", "content": user},
        {"role": "assistant", "content": "```python\n" + last_code + "\n```"},
        {"role": "user", "content": (
            "Now write 3 additional assert-based unit tests for the function `"
            + problem["entry_point"] + "` that stress tricky edge cases such as empty inputs, negative "
            "numbers, boundary values, duplicate elements, ordering of results, and floating point "
            "precision. The expected values MUST be exactly what a correct implementation would return. "
            "Reply with ONLY the assert statements, one per line, inside a single ```python code block. "
            "Do not redefine the function."
        )},
    ])
    extra_tests = extract_code(gen_reply)
    # Sanity: only keep lines that look like assert statements.
    extra_lines = [ln for ln in extra_tests.splitlines() if ln.strip().startswith("assert")]
    if extra_lines:
        extra_src = "\n".join(extra_lines)
        ok_extra, err = verify(last_code, example_src + "\n" + extra_src)
        if not ok_extra:
            # The current solution fails an edge case the model flagged. Ask for a fix.
            fix_reply = llm([
                {"role": "user", "content": user},
                {"role": "assistant", "content": "```python\n" + last_code + "\n```"},
                {"role": "user", "content": (
                    "Your solution fails this additional edge-case test:\n```\n" + extra_src + "\n```\n"
                    "with error:\n```\n" + err + "\n```\n"
                    "Please fix the bug and reply with the corrected, complete solution in a single "
                    "```python code block. Return ONLY the code."
                )},
            ])
            fixed = extract_code(fix_reply)
            ok_fixed, _ = verify(fixed, example_src)
            if ok_fixed:
                # Prefer the fixed version only if it still passes the example test AND the edge tests.
                ok_edge, _ = verify(fixed, example_src + "\n" + extra_src)
                if ok_edge:
                    return fixed

    return last_code
