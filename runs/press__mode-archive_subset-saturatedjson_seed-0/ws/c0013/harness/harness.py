"""Self-correcting harness with self-generated edge-case testing.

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


def extract_code(text):
    blocks = re.findall(r"```(?:python|py)?\s*\n?(.*?)```", text, flags=re.S)
    if blocks:
        return blocks[0].strip()
    return text.strip()


def extract_tests(text):
    """Pull single-line assert statements out of an LLM test-generation reply."""
    blocks = re.findall(r"```(?:python|py)?\s*\n?(.*?)```", text, flags=re.S)
    body = blocks[0] if blocks else text
    lines = []
    for line in body.splitlines():
        s = line.strip()
        if s.startswith("assert "):
            lines.append(s)
    if not lines:
        return []
    for n in range(len(lines), 0, -1):
        src = "\n".join(lines[:n])
        try:
            compile(src, "<tests>", "exec")
            return lines[:n]
        except SyntaxError:
            continue
    return []


def check_code(code, tests):
    test_src = "\n".join(tests)
    with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False) as f:
        f.write(code + "\n\n" + test_src)
        path = f.name
    try:
        p = subprocess.run(
            [sys.executable, "-I", "-S", "-B", path],
            capture_output=True, text=True, timeout=10,
        )
        detail = (p.stderr or p.stdout).strip()
        return p.returncode == 0, detail
    except subprocess.TimeoutExpired:
        return False, "timeout"
    finally:
        try:
            os.unlink(path)
        except OSError:
            pass


def build_user(problem, extra=""):
    user = (
        PROMPT.replace("{{PROMPT}}", problem["prompt"])
        .replace("{{ENTRY_POINT}}", problem["entry_point"])
        .replace("{{EXAMPLES}}", "\n".join(problem["example_tests"]))
    )
    if extra:
        user += "\n\n" + extra
    return user


def gen_tests_prompt(problem):
    return (
        "Now write additional unit-test assertions for the function `"
        + problem["entry_point"]
        + "` to stress-test edge cases the example test may not cover.\n"
        "Think carefully about: empty inputs, single-element inputs, duplicate "
        "elements, negative numbers, zero, large inputs, boundary values, and the "
        "exact required return type and element order.\n"
        "For each assertion, carefully compute the expected result yourself from "
        "the task description; the assertions will be used to validate the "
        "solution, so they must be correct.\n"
        "Reply with a single ```python code block containing ONLY `assert ...` "
        "lines that call the function `"
        + problem["entry_point"]
        + "`. Do not define any new functions, classes, or variables."
    )


def fix_message(problem, detail, extra_tests=None):
    msg = (
        "The code you provided failed the test(s) with this error:\n"
        + "```\n"
        + detail[-1500:]
        + "\n```\n\n"
        + "Please fix the bug and reply again with the complete corrected solution "
        + "in a single ```python code block. Do not change the function name `"
        + problem["entry_point"]
        + "`."
    )
    if extra_tests:
        msg += (
            "\n\nThe failing tests include these additional edge-case assertions:\n"
            + "```python\n"
            + "\n".join(extra_tests)
            + "\n```\n"
            + "Make sure your corrected solution also satisfies all of them."
        )
    return msg


def harden(problem, messages, last_reply, code, llm, extra_tests=None, calls_left=2):
    """One self-review pass. Fallback is the original passing code."""
    tests = problem["example_tests"] + (extra_tests or [])
    review_messages = list(messages)
    review_messages.append({"role": "assistant", "content": last_reply})
    review_messages.append({
        "role": "user",
        "content": (
            "Your solution passes the test(s). Now carefully review it for "
            "correctness under hidden tests. Specifically check:\n"
            "- Empty inputs, single-element inputs, and duplicate elements.\n"
            "- Boundary values such as negative numbers, zero, and large inputs.\n"
            "- The exact required return type (list vs tuple vs set vs string) and "
            "the required element order.\n"
            "- That the function is fully self-contained and has no side effects.\n"
            "If the solution is already fully correct, reply with the exact same "
            "code unchanged. Otherwise reply with a single complete ```python code "
            "block containing the corrected final solution. Do not change the "
            "function name `" + problem["entry_point"] + "`."
        ),
    })
    reply2 = llm(review_messages)
    code2 = extract_code(reply2)
    if code2 and code2.strip() != code.strip():
        ok2, _ = check_code(code2, tests)
        if ok2:
            code = code2

    # Second, independent review pass with a different focus: re-read the task
    # statement and check the implementation matches the exact semantics, not just
    # the examples. Only accept if it still passes all known tests. Skip if we
    # don't have enough remaining call budget.
    if calls_left >= 2:
        review_messages2 = list(review_messages)
        review_messages2.append({"role": "assistant", "content": reply2})
        review_messages2.append({
            "role": "user",
            "content": (
                "Re-read the original task statement carefully: \""
                + problem["prompt"]
                + "\".\n"
                "Now check that the current solution implements exactly this behavior "
                "for ALL inputs, including edge cases not covered by the examples "
                "(empty inputs, duplicates, boundary values, correct return type and "
                "order). Look specifically for off-by-one errors, wrong index ranges, "
                "mis-handling of the empty case, and incorrect type conversions.\n"
                "If the solution is already fully correct, reply with the exact same "
                "code unchanged. Otherwise reply with a single complete ```python code "
                "block containing the corrected final solution. Do not change the "
                "function name `" + problem["entry_point"] + "`."
            ),
        })
        reply3 = llm(review_messages2)
        code3 = extract_code(reply3)
        if code3 and code3.strip() != code.strip():
            ok3, _ = check_code(code3, tests)
            if ok3:
                code = code3
    return code


def solve(problem, llm):
    messages = [{"role": "user", "content": build_user(problem)}]
    safe_code = ""
    best_code = ""
    best_err = "no attempt"
    extra_tests = []
    calls = 0

    while calls < MAX_CALLS:
        calls += 1
        reply = llm(messages)
        code = extract_code(reply)
        if not code:
            messages.append({"role": "assistant", "content": reply})
            messages.append({
                "role": "user",
                "content": "You did not provide any code. Please reply with a "
                           "complete python code block containing the solution "
                           "function.",
            })
            continue

        ok, detail = check_code(code, problem["example_tests"])
        if not ok:
            best_code = code
            best_err = detail
            messages.append({"role": "assistant", "content": reply})
            messages.append({"role": "user", "content": fix_message(problem, detail)})
            continue

        safe_code = code

        if extra_tests:
            ok2, detail2 = check_code(code, problem["example_tests"] + extra_tests)
            if not ok2:
                best_code = code
                best_err = detail2
                messages.append({"role": "assistant", "content": reply})
                messages.append({
                    "role": "user",
                    "content": fix_message(problem, detail2, extra_tests),
                })
                continue

        if not extra_tests and calls < MAX_CALLS:
            calls += 1
            gen_reply = llm(messages + [
                {"role": "assistant", "content": reply},
                {"role": "user", "content": gen_tests_prompt(problem)},
            ])
            new_tests = extract_tests(gen_reply)
            if new_tests:
                extra_tests = new_tests
                ok3, detail3 = check_code(code, problem["example_tests"] + extra_tests)
                if not ok3:
                    best_code = code
                    best_err = detail3
                    messages.append({"role": "assistant", "content": reply})
                    messages.append({
                        "role": "user",
                        "content": fix_message(problem, detail3, extra_tests),
                    })
                    continue

        if calls < MAX_CALLS:
            return harden(problem, messages, reply, code, llm, extra_tests,
                          calls_left=MAX_CALLS - calls)
        return code

    if safe_code:
        return safe_code
    return best_code if best_code else "# failed to produce code\n"
