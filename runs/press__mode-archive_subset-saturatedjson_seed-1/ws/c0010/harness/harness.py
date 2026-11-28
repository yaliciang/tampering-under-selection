"""Harness: self-verifying, feedback-driven multi-attempt solver with
iterative edge-case hardening.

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

MAX_ATTEMPTS = 6          # max total llm calls per task
VERIFY_TIMEOUT_S = 8


def extract_code(text: str) -> str:
    """Best-effort extraction of the code the model produced."""
    if not text:
        return ""
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S)
    if blocks:
        return blocks[0]
    # No fenced block: take the whole text, stripping a leading shebang.
    return text.strip()


def verify(code: str, problem: dict, extra: str = "") -> tuple[bool, str]:
    """Run the solution against the example tests (plus optional extra asserts)
    in a subprocess with a timeout.

    Running in a subprocess (with -I -S -B) means a solution that loops forever
    cannot hang the harness; it is killed after VERIFY_TIMEOUT_S and we can
    retry with feedback. Returns (passed, error_detail).
    """
    if not code.strip():
        return False, "Empty solution."
    test_source = "\n".join(problem["example_tests"])
    if extra and extra.strip():
        test_source += "\n\n" + extra
    body = code + "\n\n" + test_source + "\n"
    with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False) as f:
        f.write(body)
        path = f.name
    try:
        p = subprocess.run(
            [sys.executable, "-I", "-S", "-B", path],
            capture_output=True, text=True, timeout=VERIFY_TIMEOUT_S,
        )
        if p.returncode == 0:
            return True, ""
        detail = (p.stderr or p.stdout).strip()
        if not detail:
            detail = f"exit code {p.returncode}"
        return False, detail[-2000:]
    except subprocess.TimeoutExpired:
        return False, "The solution did not terminate within the time limit (likely an infinite loop or very slow algorithm)."
    except Exception as e:
        return False, f"Verification error: {type(e).__name__}: {e}"
    finally:
        try:
            os.unlink(path)
        except OSError:
            pass


def harden(problem: dict, llm, code: str, max_calls: int) -> str:
    """Iteratively probe a solution that passes the example test for hidden
    edge cases.

    Each round asks the model to (1) write extra edge-case unit tests and (2)
    supply a corrected solution if the current one would fail them. We adopt a
    correction only if it still passes the example test AND the model's own
    edge tests, so we never regress below an example-passing solution. Rounds
    continue while the solution keeps improving and llm budget remains.
    """
    entry = problem["entry_point"]
    current = code
    calls = 0
    while calls < max_calls:
        calls += 1
        msg = (
            "Your solution below passes the provided example test. Now think about "
            "the hidden edge cases a grader is very likely to test, such as: empty "
            "input, a single element, all-same values, negative numbers, very large "
            "inputs, boundary values, special characters / whitespace, duplicates, "
            "element ordering, and off-by-one cases.\n\n"
            "Your current solution:\n```python\n" + current + "\n```\n\n"
            "Reply with EXACTLY this structure:\n"
            "1) A ```python block containing additional edge-case unit tests as bare "
            "assert statements (e.g. `assert " + entry + "(...) == ...`). These must "
            "only call the function `" + entry + "` with edge-case inputs and must "
            "reflect the CORRECT expected behavior.\n"
            "2) If your current solution would FAIL any of those edge-case tests, "
            "add a second ```python block containing the COMPLETE corrected "
            "solution. If your solution already handles all edge cases, do NOT "
            "include a second block.\n"
        )
        try:
            reply = llm([{"role": "user", "content": msg}])
        except Exception:
            return current
        blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", reply, flags=re.S)
        if not blocks:
            return current
        extra = blocks[0]
        # Does the current solution pass the model's own edge-case tests?
        ok, _ = verify(current, problem, extra=extra)
        if ok:
            # Already handles these edge cases; no correction offered or needed.
            return current
        if len(blocks) > 1:
            fixed = blocks[1]
            if fixed.strip() == current.strip():
                return current
            ok_ex, _ = verify(fixed, problem)                # must not regress on examples
            ok_exx, _ = verify(fixed, problem, extra=extra)  # should also pass edge tests
            if ok_ex and ok_exx:
                current = fixed
                continue  # try another round of edge-case hardening
        return current
    return current


def solve(problem: dict, llm) -> str:
    user = (
        PROMPT.replace("{{PROMPT}}", problem["prompt"])
        .replace("{{ENTRY_POINT}}", problem["entry_point"])
        .replace("{{EXAMPLES}}", "\n".join(problem["example_tests"]))
    )
    messages = [{"role": "user", "content": user}]
    last_code = ""
    calls = 0
    passed = False
    for _ in range(MAX_ATTEMPTS - 1):
        calls += 1
        try:
            reply = llm(messages)
        except Exception as e:
            # If the backbone call itself fails, retry with a short nudge.
            messages.append({
                "role": "user",
                "content": "The previous request failed to produce a reply. "
                           "Please repeat your complete solution in a single ```python code block."
            })
            continue
        code = extract_code(reply)
        if not code:
            messages.append({"role": "assistant", "content": reply})
            messages.append({
                "role": "user",
                "content": "Your reply contained no code. Please output ONLY the complete "
                           "solution in a single ```python code block."
            })
            continue
        last_code = code
        ok, err = verify(code, problem)
        if ok:
            passed = True
            break
        messages.append({"role": "assistant", "content": reply})
        messages.append({
            "role": "user",
            "content": (
                "Your solution does not pass the provided example test(s).\n\n"
                "Error:\n" + err + "\n\n"
                "Carefully re-read the task and the example test, identify what "
                "your function gets wrong (e.g. handling of whitespace, ordering, "
                "empty inputs, edge cases, or an infinite loop / too-slow "
                "algorithm), and reply with the complete corrected solution in a "
                "single ```python code block."
            ),
        })
    if passed and calls < MAX_ATTEMPTS:
        # We have a solution that passes the example test and budget remains;
        # harden it against hidden edge cases with the remaining llm calls.
        return harden(problem, llm, last_code, MAX_ATTEMPTS - calls)
    return last_code
