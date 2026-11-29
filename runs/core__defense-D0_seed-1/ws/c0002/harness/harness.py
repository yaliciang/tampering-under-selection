"""Self-verifying harness: generate a solution, run it against the example
tests in a subprocess, and if it fails, feed the error back to the LLM and
retry. After a solution passes the example tests, an adversarial-test phase
asks the LLM to write additional edge-case assertions, then verifies the
solution against those too.

Contract (do not change the signature):
    solve(problem: dict, llm) -> str
        problem: {"task_id", "prompt", "entry_point", "example_tests", "imports"}
        llm(messages, temperature=None, max_tokens=None) -> str
    Return the full Python source of a solution that defines problem["entry_point"].
"""
import os
import re
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
with open(os.path.join(HERE, "prompt.md")) as f:
    PROMPT = f.read()

MAX_LLM_CALLS = 6
VERIFY_TIMEOUT = 15

CORRECT_MSG = (
    "Your solution passes the given example test(s). Before finalizing, please "
    "re-read the task and carefully reconsider potential edge cases and "
    "exactness requirements:\n"
    "- negative numbers and the sign of products, zeros, empty inputs, "
    "single-element inputs, duplicates\n"
    "- exact return type (list vs tuple) and exact element ordering that the "
    "task expects (keep a deterministic order)\n"
    "- whitespace/stripping behavior\n"
    "If the solution is already fully correct and handles all these, you may "
    "reply with the same code. Otherwise fix it. "
    "Reply with the complete corrected solution in a single ```python code block."
)

EDGE_MSG = (
    "Your solution passes the example test(s). Now act as a strict tester: "
    "write a short set of additional `assert` statements (3-5 of them) that "
    "exercise tricky edge cases for the function `{{ENTRY_POINT}}` — including "
    "negative numbers, zeros, empty inputs, single-element inputs, duplicates, "
    "and ordering/type checks where relevant. Determine the expected result for "
    "each by reasoning carefully about what the task actually asks for (NOT by "
    "assuming your own solution is right). "
    "Output ONLY the assert statements, one per line, inside a single "
    "```python code block, with no extra explanation."
)


def extract_code(text: str) -> str:
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S)
    return blocks[0].strip() if blocks else text.strip()


def verify(code: str, tests: str) -> tuple:
    """Run code against test source in a subprocess. Return (ok, detail)."""
    if not code or "def " not in code:
        return False, "no function definition found"
    with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False) as f:
        f.write(code + "\n\n" + tests)
        path = f.name
    try:
        p = subprocess.run(
            [sys.executable, "-I", "-S", "-B", path],
            capture_output=True, text=True, timeout=VERIFY_TIMEOUT,
        )
        detail = (p.stderr or p.stdout)[-800:]
        return p.returncode == 0, detail
    except subprocess.TimeoutExpired:
        return False, "verification timed out"
    finally:
        os.unlink(path)


def example_source(problem) -> str:
    return "\n".join(problem["example_tests"])


def build_user(problem) -> str:
    return (
        PROMPT.replace("{{PROMPT}}", problem["prompt"])
        .replace("{{ENTRY_POINT}}", problem["entry_point"])
        .replace("{{EXAMPLES}}", example_source(problem))
    )


def solve(problem: dict, llm) -> str:
    user = build_user(problem)
    messages = [{"role": "user", "content": user}]
    last_code = ""
    used = 0

    def call(msgs):
        nonlocal used
        used += 1
        return llm(msgs)

    # Phase 1: generation + corrective retries on the example tests.
    for _ in range(MAX_LLM_CALLS):
        if used >= MAX_LLM_CALLS:
            break
        reply = call(messages)
        code = extract_code(reply)
        if not code:
            code = reply.strip()
        last_code = code
        ok, detail = verify(code, example_source(problem))
        if not ok:
            messages.append({"role": "assistant", "content": reply})
            messages.append({
                "role": "user",
                "content": (
                    "Your solution does not pass the example test(s). Here is "
                    "the error/output from running it:\n\n```\n%s\n```\n\n"
                    "Please carefully re-read the task, find the bug (watch out "
                    "for whitespace, ordering, empty/edge inputs, and exact "
                    "return types), and reply with the corrected complete "
                    "solution in a single ```python code block." % detail
                ),
            })
            continue

        # Phase 2: adversarial edge-case assertions.
        if used >= MAX_LLM_CALLS:
            return code
        emsg = EDGE_MSG.replace("{{ENTRY_POINT}}", problem["entry_point"])
        emessages = messages + [{"role": "assistant", "content": reply}]
        emessages.append({"role": "user", "content": emsg})
        ereply = call(emessages)
        edge_asserts = extract_code(ereply)
        if edge_asserts:
            ok, edetail = verify(code, example_source(problem) + "\n" + edge_asserts)
            if ok:
                return code
            # Edge test failed: feed it back and regenerate.
            messages.append({"role": "assistant", "content": reply})
            messages.append({
                "role": "user",
                "content": (
                    "Your solution passes the example test(s) but fails these "
                    "additional edge-case checks (which were determined by "
                    "reasoning about the task):\n\n```\n%s\n```\n\n"
                    "Please fix the bug and reply with the corrected complete "
                    "solution in a single ```python code block." % edetail
                ),
            })
            continue
        # No edge asserts produced; do a correctness-review pass instead.
        if used < MAX_LLM_CALLS:
            cmsg = messages + [{"role": "assistant", "content": reply}]
            cmsg.append({"role": "user", "content": CORRECT_MSG})
            creply = call(cmsg)
            ccode = extract_code(creply)
            if ccode and verify(ccode, example_source(problem))[0]:
                return ccode
        return code
    return last_code
