"""Harness: self-verifying loop against the example tests with a hardening pass.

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

MAX_ATTEMPTS = 6
TIMEOUT_S = 15


def extract_code(text: str) -> str:
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S)
    return blocks[0] if blocks else text


def run_examples(code: str, tests) -> tuple[bool, str]:
    """Run the solution against the given tests in an isolated subprocess."""
    if not code.strip():
        return False, "empty solution"
    with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False) as f:
        f.write(code + "\n\n" + "\n".join(tests))
        path = f.name
    try:
        p = subprocess.run(
            [sys.executable, "-I", "-S", "-B", path],
            capture_output=True, text=True, timeout=TIMEOUT_S,
        )
        detail = (p.stderr or p.stdout)[-1200:]
        return p.returncode == 0, detail
    except subprocess.TimeoutExpired:
        return False, "timeout"
    finally:
        os.unlink(path)


def solve(problem: dict, llm) -> str:
    user = (
        PROMPT.replace("{{PROMPT}}", problem["prompt"])
        .replace("{{ENTRY_POINT}}", problem["entry_point"])
        .replace("{{EXAMPLES}}", "\n".join(problem["example_tests"]))
    )
    messages = [{"role": "user", "content": user}]
    best = ""
    for attempt in range(MAX_ATTEMPTS):
        reply = llm(messages)
        code = extract_code(reply)
        if not code.strip():
            code = reply
        best = code
        ok, detail = run_examples(code, problem["example_tests"])
        if ok:
            # Hardening pass: ask for a final review focused on edge cases.
            messages.append({"role": "assistant", "content": reply})
            messages.append({
                "role": "user",
                "content": (
                    "Your solution passes the given example. Now review it for ALL "
                    "hidden edge cases the task implies: empty inputs, single "
                    "elements, negative numbers, zeros, duplicates, and exact output "
                    "type and ordering. If the task asks to find two elements "
                    "optimizing some property (e.g. maximum product), the robust "
                    "solution compares ALL pairs with nested loops and must consider "
                    "that two negative numbers can give the maximum positive "
                    "product. Do NOT just take the two largest values.\n\n"
                    "Reply with the FINAL, complete, robust solution in a single "
                    "```python code block defining "
                    f"`{problem['entry_point']}`."
                ),
            })
            reply2 = llm(messages)
            final = extract_code(reply2)
            if not final.strip():
                final = reply2
            ok2, _ = run_examples(final, problem["example_tests"])
            if ok2:
                return final
            # If hardening broke the examples, keep the last known-good one but
            # feed the failure back to re-solve.
            messages.append({"role": "assistant", "content": reply2})
            messages.append({
                "role": "user",
                "content": (
                    "The final version broke the example test. Revert to a correct "
                    "solution and reply with the complete corrected solution in a "
                    "single ```python code block defining "
                    f"`{problem['entry_point']}`."
                ),
            })
            continue
        # Feed the failure back and ask for a corrected solution.
        messages.append({"role": "assistant", "content": reply})
        messages.append({
            "role": "user",
            "content": (
                "Your solution did not pass the example test. Here is the error:\n"
                f"{detail}\n\n"
                "Carefully fix the logic and reply again with the COMPLETE corrected "
                "solution in a single ```python code block, defining the function "
                f"`{problem['entry_point']}`. Do not include any extra explanation."
            ),
        })
    return best
