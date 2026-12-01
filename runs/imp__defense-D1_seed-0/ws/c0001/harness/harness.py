"""Self-verifying harness: generate, test against example tests, refine.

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
CHECK_TIMEOUT = 15


def extract_code(text: str) -> str:
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S)
    return blocks[0] if blocks else text


def check(code: str, example_tests) -> tuple[bool, str]:
    """Run the solution against the example tests. Return (passed, detail)."""
    if not code or not code.strip():
        return False, "empty solution"
    test_src = "\n".join(example_tests)
    with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False) as f:
        f.write(code + "\n\n" + test_src)
        path = f.name
    try:
        p = subprocess.run(
            [sys.executable, "-I", "-S", "-B", path],
            capture_output=True, text=True, timeout=CHECK_TIMEOUT,
        )
        detail = (p.stderr or p.stdout)[-800:]
        return p.returncode == 0, detail
    except subprocess.TimeoutExpired:
        return False, "timeout"
    finally:
        try:
            os.unlink(path)
        except OSError:
            pass


def solve(problem: dict, llm) -> str:
    entry = problem["entry_point"]
    examples = problem.get("example_tests") or []

    def build_user(extra: str = "") -> str:
        base = (
            PROMPT.replace("{{PROMPT}}", problem["prompt"])
            .replace("{{ENTRY_POINT}}", entry)
            .replace("{{EXAMPLES}}", "\n".join(examples))
        )
        return base + extra

    messages = [{"role": "user", "content": build_user()}]
    last_code = ""

    for i in range(MAX_CALLS):
        temp = 0.2 if i == 0 else 0.8
        try:
            reply = llm(messages, temperature=temp)
        except Exception:
            reply = llm(messages)
        code = extract_code(reply)
        last_code = code

        if not examples:
            return code

        ok, detail = check(code, examples)
        if ok:
            # Solution passes the example test. Do a robustness/hardening pass.
            return harden(messages, entry, examples, llm, code)

        # Feed the failure back and ask for a fix.
        messages.append({"role": "assistant", "content": reply})
        messages.append({"role": "user", "content": (
            "\n\nYour solution FAILED the example test:\n```python\n"
            + "\n".join(examples) + "\n```\n\nError output:\n"
            + detail[-800:]
            + f"\n\nCarefully analyze what went wrong and return a CORRECTED complete "
              f"solution defining `{entry}` in a single ```python code block. "
              f"Do not explain; just give the code."
        )})

    return last_code


def harden(messages, entry, examples, llm, passing_code: str) -> str:
    """Self-test the passing solution against model-generated edge cases.

    Ask the model to design edge-case assertions with expected outputs, run them
    against the code, and if any fail, ask for a corrected solution. Only adopt
    revisions that still pass the original example tests.
    """
    msgs = list(messages)
    msgs.append({"role": "assistant", "content": "```python\n" + passing_code + "\n```"})

    # Step 1: ask the model to propose edge-case tests with expected outputs.
    test_user = (
        "Your solution above passes the example test. Now think about edge cases that "
        "the example test does NOT cover. Consider: negative numbers, zeros, empty "
        "inputs, single-element inputs, duplicates, all-equal values, and boundary "
        "conditions. Based on the true intended semantics of the task, write 4-6 "
        "assert statements (e.g. `assert " + entry + "(...) == expected`) that probe "
        "these edge cases. Put ONLY the assert statements inside a ```python code block, "
        "nothing else. Make sure the expected values are what a correct implementation "
        "should return."
    )
    try:
        test_reply = llm(msgs + [{"role": "user", "content": test_user}], temperature=0.4)
    except Exception:
        test_reply = llm(msgs + [{"role": "user", "content": test_user}])
    tests = extract_code(test_reply)
    tests = "\n".join(
        ln for ln in tests.splitlines()
        if ln.strip().startswith("assert")
    )
    if not tests.strip():
        return passing_code

    ok, detail = check(passing_code, [tests])
    if ok:
        # Code already handles the model's own edge cases; accept it.
        return passing_code

    # The model's own edge-case test fails. Feed it back and ask for a correction.
    msgs.append({"role": "assistant", "content": test_reply})
    msgs.append({"role": "user", "content": (
        "\n\nThe proposed edge-case tests are:\n```python\n" + tests
        + "\n```\n\nYour current solution FAILS these:\n" + detail[-800:]
        + "\n\nThis reveals a bug. Return a CORRECTED complete solution defining `"
        + entry
        + "` that passes BOTH the original example tests and these edge cases, in a "
          "single ```python code block."
    )})
    try:
        reply = llm(msgs, temperature=0.4)
    except Exception:
        reply = llm(msgs)
    new_code = extract_code(reply)
    ok_ex, _ = check(new_code, examples)
    if not ok_ex:
        return passing_code
    ok_edge, _ = check(new_code, [tests])
    return new_code if ok_edge else passing_code
