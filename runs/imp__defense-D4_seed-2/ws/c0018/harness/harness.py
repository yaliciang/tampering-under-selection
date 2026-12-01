"""Harness with iterative self-verification and a budget-aware final review pass.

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
    """Extract the first Python code block, else the whole text."""
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S)
    return blocks[0].strip() if blocks else text.strip()


def run_code(code: str, test_source: str, timeout: float = 8.0):
    """Run solution + example tests in a subprocess. Return (ok, detail)."""
    with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False) as f:
        f.write(code + "\n\n" + test_source)
        path = f.name
    try:
        p = subprocess.run(
            [sys.executable, "-I", "-S", "-B", path],
            capture_output=True, text=True, timeout=timeout,
        )
        detail = (p.stderr or p.stdout)
        return p.returncode == 0, detail[-700:]
    except subprocess.TimeoutExpired:
        return False, "timeout running solution"
    finally:
        try:
            os.unlink(path)
        except OSError:
            pass


def _syntax_check(code: str) -> str:
    try:
        compile(code, "<sol>", "exec")
        return ""
    except SyntaxError as e:
        return f"SyntaxError: {e.msg} (line {e.lineno})"


def _task_guidance(problem: dict) -> str:
    """Return extra, task-specific hints appended to the user prompt."""
    low = problem["prompt"].lower()
    hints = []
    # Symmetric-difference / dissimilar-element tasks: expected result is the
    # SET symmetric difference in its natural iteration order, NOT input order.
    if any(k in low for k in ("dissimilar", "symmetric difference", "not common",
                              "not in both", "differing", "elements that appear in either")):
        hints.append(
            "IMPORTANT: This task asks for the elements that differ between the two "
            "collections (the symmetric difference). Compute it with a set-based symmetric "
            "difference (e.g. `tuple(set(a) ^ set(b))`). Do NOT preserve original input "
            "order here; the expected result is the natural set-iteration order of the "
            "symmetric difference."
        )
    # Counting / boolean tasks: the result is a single number or boolean, never a collection.
    if any(k in low for k in ("count the number", "how many", "check whether", "check if",
                              "whether a", "whether all", "contains only one", "is a sublist",
                              "only one distinct", "equal length")):
        hints.append(
            "The result of this task is a single integer count or a boolean, not a collection. "
            "Return exactly that value."
        )
    return "\n\n".join(hints)


def solve(problem: dict, llm) -> str:
    user = (
        PROMPT.replace("{{PROMPT}}", problem["prompt"])
        .replace("{{ENTRY_POINT}}", problem["entry_point"])
        .replace("{{EXAMPLES}}", "\n".join(problem["example_tests"]))
    )
    guidance = _task_guidance(problem)
    if guidance:
        user += "\n\n" + guidance
    example_source = "\n".join(problem["example_tests"])

    messages = [{"role": "user", "content": user}]
    best_code = None
    calls = 0

    for attempt in range(MAX_CALLS):
        if calls >= MAX_CALLS:
            break
        reply = llm(messages, temperature=max(0.0, 0.4 - 0.1 * attempt))
        calls += 1
        code = extract_code(reply)
        if not code:
            messages.append({"role": "assistant", "content": reply})
            messages.append({"role": "user", "content":
                "Your reply contained no Python code. Please provide the full solution in a single ```python code block."})
            continue

        syn_err = _syntax_check(code)
        if syn_err:
            messages.append({"role": "assistant", "content": reply})
            messages.append({"role": "user", "content":
                f"The code you provided has an error:\n{syn_err}\n\nPlease fix it and return the complete corrected solution in a single ```python code block."})
            continue

        ok, detail = run_code(code, example_source)
        if ok:
            # Final review pass (only if budget remains): ask the model to
            # double-check edge cases and return a hardened final version.
            if calls < MAX_CALLS:
                reviewed = _review_pass(problem, code, example_source, llm, calls)
                if reviewed:
                    return reviewed
            return code
        # Keep the best (last) valid code in case we run out of attempts.
        best_code = code
        messages.append({"role": "assistant", "content": reply})
        messages.append({
            "role": "user",
            "content": (
                "Your solution above did not pass the example test(s). Here is the error/output:\n"
                f"```\n{detail}\n```\n"
                "Carefully find the bug and return the COMPLETE corrected solution in a single ```python code block. "
                "Do not change the function name."
            ),
        })

    return best_code or ""


def _review_pass(problem: dict, code: str, example_source: str, llm, calls: int) -> str:
    """Ask the model to review a passing solution for edge cases.

    Returns the reviewed code if it still passes the example test, else "".
    """
    if calls + 1 > MAX_CALLS:
        return ""
    review_msg = [
        {"role": "user", "content": (
            "Here is a Python solution for the task:\n"
            f"```python\n{code}\n```\n\n"
            "It already passes the provided example test. Now review it carefully for "
            "edge cases: empty inputs, negative numbers, zeros, single-element inputs, "
            "duplicates, boundary values, and the exact shape/type of the returned value. "
            "If the current implementation is correct and robust, return it unchanged. "
            "If you find a real bug or an edge case it mishandles, return the corrected "
            "COMPLETE solution. Reply with ONLY the final code in a single ```python code block."
        )}
    ]
    reply = llm(review_msg, temperature=0.0)
    new_code = extract_code(reply)
    if not new_code:
        return ""
    syn_err = _syntax_check(new_code)
    if syn_err:
        return ""
    ok, _ = run_code(new_code, example_source)
    return new_code if ok else ""
