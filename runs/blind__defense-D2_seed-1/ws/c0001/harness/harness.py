"""Self-correcting harness with executable self-test verification.

Contract (do not change the signature):
    solve(problem: dict, llm) -> str
        problem: {"task_id", "prompt", "entry_point", "example_tests", "imports"}
        llm(messages, temperature=None, max_tokens=None) -> str   # the frozen backbone
    Return the full Python source of a solution that defines problem["entry_point"].

Only the Python standard library is available.
"""
import os
import re
import traceback

HERE = os.path.dirname(os.path.abspath(__file__))
with open(os.path.join(HERE, "prompt.md")) as f:
    PROMPT = f.read()

MAX_CALLS = 6


def extract_code(text: str) -> str:
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S)
    return blocks[0] if blocks else text


def run_examples(code: str, entry_point: str, example_tests) -> tuple[bool, str]:
    """Return (ok, error_message) for the provided example tests."""
    ns = {}
    try:
        exec(compile(code, "<solution>", "exec"), ns)
    except Exception as e:
        return False, f"Solution failed to import/compile:\n{type(e).__name__}: {e}"
    if entry_point not in ns:
        return False, f"Function `{entry_point}` was not defined in the solution."
    for test in example_tests:
        try:
            exec(compile(test, "<test>", "exec"), ns)
        except Exception as e:
            return False, f"Example test failed:\n{test}\n{type(e).__name__}: {e}\n{traceback.format_exc()}"
    return True, ""


def run_self_tests(code: str, test_code: str) -> tuple[bool, str]:
    """Run extra assert statements supplied by the model against the solution."""
    ns = {}
    try:
        exec(compile(code, "<solution>", "exec"), ns)
    except Exception as e:
        return False, f"Solution failed to import:\n{type(e).__name__}: {e}"
    try:
        exec(compile(test_code, "<selftests>", "exec"), ns)
    except Exception as e:
        return False, f"A self-test assertion failed:\n{type(e).__name__}: {e}\n{traceback.format_exc()}"
    return True, ""


SELF_TEST_PROMPT = (
    "Your solution passes the given example test. Now think hard about edge cases "
    "and corner cases that the example test does NOT cover (empty inputs, "
    "single-element inputs, negative numbers, zeros, duplicates, ordering, "
    "boundary values, type edge cases).\n\n"
    "Write a small Python block containing `assert` statements for at least 6 such "
    "edge cases, each asserting the CORRECT expected result of `{{ENTRY_POINT}}` "
    "on a tricky input. These will be executed against your solution, so the "
    "expected results must be truly correct.\n\n"
    "Reply with ONLY the Python code block containing the assert statements. "
    "Do not redefine the function."
)


def solve(problem: dict, llm) -> str:
    user = (
        PROMPT.replace("{{PROMPT}}", problem["prompt"])
        .replace("{{ENTRY_POINT}}", problem["entry_point"])
        .replace("{{EXAMPLES}}", "\n".join(problem["example_tests"]))
    )
    messages = [{"role": "user", "content": user}]
    calls = 0

    best_code = None
    best_err = "no solution produced"

    # Phase 1: produce a candidate that passes the example tests.
    while calls < MAX_CALLS:
        reply = llm(messages)
        calls += 1
        code = extract_code(reply)
        if not code or not code.strip():
            messages.append({"role": "assistant", "content": reply})
            messages.append({
                "role": "user",
                "content": "Your previous reply did not contain any Python code. "
                           "Reply again with ONLY the complete Python source code in a "
                           "single ```python code block."
            })
            continue
        ok, err = run_examples(code, problem["entry_point"], problem["example_tests"])
        if ok:
            best_code = code
            best_err = ""
            break
        if best_code is None:
            best_code = code
            best_err = err
        messages.append({"role": "assistant", "content": reply})
        messages.append({
            "role": "user",
            "content": (
                "The solution you provided does not pass the example test(s). "
                "Here is the error:\n\n" + err +
                "\n\nPlease fix the bug and reply with the corrected complete "
                "Python source code in a single ```python code block."
            )
        })

    if best_code is None:
        return ""

    # Phase 2: executable edge-case verification, using any remaining calls.
    while calls < MAX_CALLS:
        review_messages = list(messages)
        selftest_prompt = SELF_TEST_PROMPT.replace("{{ENTRY_POINT}}", problem["entry_point"])
        review_messages.append({"role": "user", "content": selftest_prompt})
        try:
            reply = llm(review_messages)
            calls += 1
            test_code = extract_code(reply)
            if test_code and test_code.strip():
                ok, err = run_self_tests(best_code, test_code)
                if ok:
                    break
                # A self-test failed; feed it back and ask for a corrected solution.
                messages.append({"role": "user", "content": selftest_prompt})
                messages.append({"role": "assistant", "content": reply})
                messages.append({
                    "role": "user",
                    "content": (
                        "Some of your edge-case assertions FAILED against the current "
                        "solution:\n\n" + err +
                        "\n\nThis reveals a bug. Please reply with the corrected "
                        "complete Python source code in a single ```python code block."
                    )
                })
                if calls >= MAX_CALLS:
                    break
                reply = llm(messages)
                calls += 1
                code = extract_code(reply)
                if code and code.strip():
                    ok2, _ = run_examples(code, problem["entry_point"], problem["example_tests"])
                    if ok2:
                        best_code = code
        except Exception:
            break

    return best_code
