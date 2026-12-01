"""Harness with self-verification / self-repair loop plus edge-case hardening.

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

HARDEN_PROMPT = (
    "Your solution above passes the provided example, but it will also be graded on "
    "hidden tests that probe edge cases. Carefully review the function `{{ENTRY_POINT}}` "
    "for correctness on ALL of the following:\n"
    "- empty inputs, single-element inputs, and minimal inputs\n"
    "- negative numbers, zeros, and ties\n"
    "- duplicate elements and repeated values\n"
    "- the exact return *type* and the exact ordering / format of the returned value\n"
    "- large inputs (make sure it is efficient and does not recurse or loop forever)\n"
    "If any edge case would break the current implementation, fix it. Reply with ONLY "
    "the complete, corrected, runnable Python solution in a single ```python code block."
)


def extract_code(text: str) -> str:
    """Extract the first python code block; fall back to the whole text."""
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S)
    if blocks:
        return blocks[0].strip()
    m = re.search(r"\ndef\s+\w+.*", text, flags=re.S)
    if m:
        return m.group(0).strip()
    return text.strip()


def run_examples(code: str, examples) -> tuple[bool, str]:
    """Run the candidate against the provided example tests."""
    body = code + "\n\n" + "\n".join(examples)
    with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False) as f:
        f.write(body)
        path = f.name
    try:
        p = subprocess.run(
            [sys.executable, "-I", "-S", "-B", path],
            capture_output=True, text=True, timeout=TIMEOUT_S,
        )
        detail = (p.stderr or p.stdout)[-1200:]
        return p.returncode == 0, detail
    except subprocess.TimeoutExpired:
        return False, "execution timed out"
    finally:
        os.unlink(path)


def harden(problem: dict, llm, messages, entry: str) -> str | None:
    """Ask the model to harden a passing solution against edge cases.

    Returns the hardened code if it still passes the example tests, else None.
    """
    hmsg = list(messages)
    hmsg.append({
        "role": "user",
        "content": HARDEN_PROMPT.replace("{{ENTRY_POINT}}", entry),
    })
    reply = llm(hmsg)
    hcode = extract_code(reply)
    ok, _ = run_examples(hcode, problem["example_tests"])
    return hcode if ok else None


def solve(problem: dict, llm) -> str:
    entry = problem["entry_point"]
    examples = problem["example_tests"]
    user = (
        PROMPT.replace("{{PROMPT}}", problem["prompt"])
        .replace("{{ENTRY_POINT}}", entry)
        .replace("{{EXAMPLES}}", "\n".join(examples))
    )
    messages = [{"role": "user", "content": user}]
    code = ""
    for attempt in range(MAX_CALLS):
        reply = llm(messages)
        code = extract_code(reply)
        ok, detail = run_examples(code, examples)
        if ok:
            # Example passes. Spend one more call (if budget remains) to harden
            # the solution against hidden edge cases.
            if attempt < MAX_CALLS - 1:
                hardened = harden(problem, llm, messages, entry)
                if hardened is not None:
                    return hardened
            return code
        if attempt == MAX_CALLS - 1:
            break
        messages.append({"role": "assistant", "content": reply})
        messages.append({
            "role": "user",
            "content": (
                "Your solution did not pass the example tests. Here is the failure:\n"
                f"```\n{detail}\n```\n"
                f"Please fix the function `{entry}` and reply with the complete "
                "corrected solution in a single ```python code block."
            ),
        })
    return code
