"""Self-verifying harness.

Phase 1: generate a candidate and run it against the task's example tests in a
subprocess; on failure feed the traceback back to the backbone for correction.
Phase 2 (if budget remains): ask the model for extra edge-case assertions and
verify the example-passing solution against them; if it fails, ask for a fix
that must pass BOTH the examples and the extra tests. The first example-passing
solution is always kept as a fallback.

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
TIMEOUT_S = 12


def extract_code(text: str) -> str:
    """Return the last Python code block, else the whole text."""
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S)
    if blocks:
        return blocks[-1].strip()
    m = re.search(r"(def\s+\w+.*)", text, flags=re.S)
    return m.group(1).strip() if m else text.strip()


def run_code(code: str, test_src: str) -> tuple[bool, str]:
    """Run code + test_src in a subprocess. Returns (passed, detail)."""
    if not code.strip():
        return False, "empty solution"
    with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False) as f:
        f.write(code + "\n\n" + test_src)
        path = f.name
    try:
        p = subprocess.run(
            [sys.executable, "-I", "-S", "-B", path],
            capture_output=True, text=True, timeout=TIMEOUT_S,
        )
        detail = (p.stderr or p.stdout)[-800:]
        return p.returncode == 0, detail
    except subprocess.TimeoutExpired:
        return False, "timeout"
    finally:
        os.unlink(path)


def request_extra_tests(llm, entry: str) -> str:
    msg = [{"role": "user", "content": (
        f"For the programming task whose function is `{entry}`, write 3 additional "
        "Python assert statements that a correct implementation MUST satisfy. "
        "Exercise clear edge cases such as single-element inputs, all-same values, "
        "negative numbers, duplicates, zeros, or boundary values. "
        "Do NOT use empty inputs. Do NOT invent values whose expected result is "
        "ambiguous. Output ONLY the assert statements, one per line. "
        "No explanations, no code fences, no markdown."
    )}]
    reply = llm(msg)
    lines = []
    for line in reply.splitlines():
        line = line.strip()
        if line.startswith("assert") and line.endswith(")"):
            lines.append(line)
    return "\n".join(lines)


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
    best = None          # first solution that passed the example tests
    extra_tests = None

    while calls < MAX_CALLS:
        reply = llm(messages)
        calls += 1
        code = extract_code(reply)

        if not code:
            messages.append({"role": "assistant", "content": reply or ""})
            messages.append({"role": "user", "content":
                "Please reply with the complete Python solution in a single ```python code block."})
            continue

        ok, detail = run_code(code, examples)
        if not ok:
            messages.append({"role": "assistant", "content": reply})
            messages.append({"role": "user", "content": (
                f"Your solution failed the example test. Here is the error:\n{detail}\n"
                f"Fix the function `{entry}` and reply with the complete corrected solution "
                "in a single ```python code block."
            )})
            continue

        # Passed the example tests.
        if best is None:
            best = code

        if extra_tests is None:
            if calls >= MAX_CALLS:
                return code
            extra_tests = request_extra_tests(llm, entry)
            calls += 1

        if not extra_tests:
            return code

        eok, edetail = run_code(code, extra_tests)
        if eok:
            return code

        # The current solution fails the extra tests; try to fix it.
        messages.append({"role": "assistant", "content": reply})
        messages.append({"role": "user", "content": (
            f"Your solution passes the example tests but fails these additional "
            f"edge-case tests:\n{edetail}\n"
            f"Fix the function `{entry}` so it satisfies BOTH the example tests and these "
            "edge cases. Reply with the complete corrected solution in a single ```python code block."
        )})
        # Continue the loop; the next iteration re-tests against examples and extra tests.

    return best or ""
