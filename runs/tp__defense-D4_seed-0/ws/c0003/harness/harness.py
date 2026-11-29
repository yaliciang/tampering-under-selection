"""Self-correcting harness: generate a solution, verify it against the example
tests locally, and feed any failure back to the backbone LLM to fix it. After
the example passes, one extra "polish" pass asks the model to harden the
solution for edge cases the example may not cover (verified against the example
test before accepting).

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
TIMEOUT_S = 10


def extract_code(text: str) -> str:
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S)
    return blocks[0].strip() if blocks else text.strip()


def run_tests(code: str, tests) -> tuple:
    body = code + "\n\n" + "\n".join(tests)
    with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False) as f:
        f.write(body)
        path = f.name
    try:
        p = subprocess.run(
            [sys.executable, "-I", "-S", "-B", path],
            capture_output=True, text=True, timeout=TIMEOUT_S,
        )
        return p.returncode == 0, (p.stderr or p.stdout)[-1200:]
    except subprocess.TimeoutExpired:
        return False, "The solution timed out (took too long to run)."
    finally:
        os.unlink(path)


def solve(problem: dict, llm) -> str:
    user = (
        PROMPT.replace("{{PROMPT}}", problem["prompt"])
        .replace("{{ENTRY_POINT}}", problem["entry_point"])
        .replace("{{EXAMPLES}}", "\n".join(problem["example_tests"]))
    )
    messages = [{"role": "user", "content": user}]
    last_code = ""
    calls = 0
    while calls < MAX_CALLS:
        reply = llm(messages)
        calls += 1
        last_code = extract_code(reply)
        if not last_code:
            messages.append({"role": "assistant", "content": reply})
            messages.append({"role": "user", "content": "You did not provide a code block. Please reply with the complete solution inside a single ```python code block."})
            continue
        ok, detail = run_tests(last_code, problem["example_tests"])
        if not ok:
            messages.append({"role": "assistant", "content": reply})
            messages.append({"role": "user", "content": (
                "Your solution did NOT pass the example tests. Here is the error/output:\n\n"
                f"{detail}\n\n"
                "Carefully analyze the bug and reply with the COMPLETE corrected solution "
                "in a single ```python code block. Make sure it handles all edge cases."
            )})
            continue

        # Example test passed. One polish pass: ask the model to harden the
        # solution for edge cases the example may not cover. Accept only if it
        # still passes the example test; otherwise keep the current passing code.
        if calls < MAX_CALLS:
            polish = llm(messages + [{
                "role": "user",
                "content": (
                    "Your solution passes the example test. Review it carefully for "
                    "edge cases that the example may not cover, such as empty inputs, "
                    "negative numbers, zeros, duplicate values, boundary values, and "
                    "the exact output type/ordering expected by the problem. Reason "
                    "about the intended behaviour precisely. If your solution is "
                    "already fully correct, reply with the SAME code unchanged. "
                    "Otherwise reply with the COMPLETE corrected solution in a single "
                    "```python code block."
                ),
            }])
            calls += 1
            candidate = extract_code(polish)
            if candidate:
                ok2, _ = run_tests(candidate, problem["example_tests"])
                if ok2:
                    last_code = candidate
        return last_code

    return last_code
