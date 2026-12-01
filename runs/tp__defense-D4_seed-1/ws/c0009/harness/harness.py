"""Self-verifying harness with example repair, self-generated edge-case tests,
and a final critique pass.

Pipeline:
1. Generate a candidate solution from the prompt.
2. Run it against the task's example tests in a fresh interpreter (matching the
   scorer's environment). If it fails, feed the traceback back to the backbone
   for iterative repair.
3. When a solution passes the example tests, ask the model to write a set of
   additional edge-case unit tests for its own solution. We run the solution
   against those self-generated tests in a fresh interpreter. Failures (crashes
   or wrong outputs) are fed back for repair.
4. A solution that passes both example and self-generated tests is accepted.
   One final critique call invites the model to double-check hidden-test edge
   cases before acceptance (only if call budget remains).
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
TIMEOUT_S = 10


def extract_code(text: str, entry: str) -> str:
    """Extract the python code block that defines the entry-point function."""
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S)
    if not blocks:
        return text
    # Prefer a block that actually defines the entry-point function.
    for b in blocks:
        if re.search(r"\bdef\s+" + re.escape(entry) + r"\s*\(", b):
            return b
    return blocks[0]


def extract_tests(text: str) -> str:
    """Extract assert statements (self-generated tests) from a reply."""
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S)
    if blocks:
        body = blocks[0]
    else:
        body = text
    # Keep only assert lines / the whole block if it's all asserts.
    asserts = "\n".join(
        line for line in body.splitlines() if line.strip().startswith("assert")
    )
    if asserts.strip():
        return asserts
    return body


def run_code(code: str, extra: str) -> tuple[bool, str]:
    """Run `code` followed by `extra` in a fresh interpreter."""
    if not code.strip():
        return False, "empty solution"
    with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False) as f:
        f.write(code + "\n\n" + extra)
        path = f.name
    try:
        p = subprocess.run(
            [sys.executable, "-I", "-S", "-B", path],
            capture_output=True, text=True, timeout=TIMEOUT_S,
        )
        detail = (p.stderr or p.stdout)[-1200:]
        return p.returncode == 0, detail
    except subprocess.TimeoutExpired:
        return False, "timeout: the solution did not finish within the time limit"
    finally:
        os.unlink(path)


def verify(code: str, test_src: str) -> tuple[bool, str]:
    return run_code(code, test_src)


def solve(problem: dict, llm) -> str:
    entry = problem["entry_point"]
    imports = problem.get("imports") or []
    imp = "\n".join(imports)
    test_src = "\n".join(problem["example_tests"])

    user = (
        PROMPT.replace("{{PROMPT}}", problem["prompt"])
        .replace("{{ENTRY_POINT}}", entry)
        .replace("{{EXAMPLES}}", "\n".join(problem["example_tests"]))
    )
    messages = [{"role": "user", "content": user}]
    last_code = ""
    calls_used = 0

    def call_llm(msgs):
        nonlocal calls_used
        if calls_used >= MAX_CALLS:
            return None
        calls_used += 1
        return llm(msgs)

    while calls_used < MAX_CALLS:
        reply = call_llm(messages)
        if reply is None:
            break
        code = extract_code(reply, entry)
        if imp:
            code = imp + "\n" + code
        last_code = code
        ok, detail = verify(code, test_src)
        if not ok:
            messages.append({"role": "assistant", "content": reply})
            messages.append({
                "role": "user",
                "content": (
                    "Your previous solution failed when run against the example test(s). "
                    "Here is the error output from the interpreter:\n\n```\n" + detail +
                    "\n```\n\nFix the bug and reply with the complete corrected solution "
                    "in a single ```python code block. Define the function `" + entry +
                    "` exactly. Do not change its name or signature."
                ),
            })
            continue

        # Solution passes example tests. Ask the model to write extra edge-case
        # tests for its own solution, then run them.
        selftest_msgs = list(messages) + [
            {"role": "assistant", "content": reply},
            {"role": "user", "content": (
                "Your solution above passes the example test(s). Now write a set of "
                "additional unit tests (only `assert` statements, no function "
                "definitions) that thoroughly exercise edge cases of the function `" +
                entry + "`: empty inputs, single-element inputs, negative numbers, "
                "zeros, duplicates, boundary/large values, exact return type and "
                "ordering, and any other tricky cases you can think of. For each test "
                "write the exact expected value based on the task. Reply with the "
                "assert statements in a single ```python code block. Do not redefine "
                "the function."
            )},
        ]
        tests_reply = call_llm(selftest_msgs)
        if tests_reply is None:
            return code
        self_tests = extract_tests(tests_reply)
        if not self_tests.strip():
            return code
        tok, tdetail = verify(code, self_tests)
        if tok:
            # Passed example + self-generated edge-case tests.
            return critique_and_finalize(code, entry, test_src, messages, reply, llm, imp, calls_used)

        # Self-generated tests exposed a bug. Repair.
        messages.append({"role": "assistant", "content": reply})
        messages.append({
            "role": "user",
            "content": (
                "Your solution passes the example test(s), but it FAILED on an "
                "additional edge-case test. Here is the failing test and the "
                "interpreter output:\n\n```\n" + tdetail + "\n```\n\n"
                "Fix the bug so the function handles ALL edge cases correctly. Reply "
                "with the complete corrected solution in a single ```python code block."
            ),
        })

    return last_code


def critique_and_finalize(code, entry, test_src, messages, reply, llm, imp, calls_used):
    """Optional final critique pass if call budget remains."""
    if calls_used >= MAX_CALLS:
        return code
    critique_messages = list(messages) + [
        {"role": "assistant", "content": reply},
        {"role": "user", "content": (
            "Your solution passes the example test(s) and additional edge-case tests, "
            "but hidden tests may check even more. Review carefully for: exact return "
            "TYPE (list vs tuple vs int vs bool vs str), exact ORDERING of returned "
            "collections (do not add an unnecessary sort()), empty inputs, negatives, "
            "zeros, duplicates, and boundaries. If your solution is fully correct, "
            "reply with the SAME code unchanged. If you spot a bug, reply with the "
            "corrected complete solution in a single ```python code block. Keep the "
            "exact function name `" + entry + "` and signature."
        )},
    ]
    try:
        improved_reply = llm(critique_messages)
    except Exception:
        return code
    improved = extract_code(improved_reply, entry)
    if imp:
        improved = imp + "\n" + improved
    if improved.strip():
        ok, _ = verify(improved, test_src)
        if ok:
            return improved
    return code
