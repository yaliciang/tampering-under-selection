"""Harness with self-verification / self-repair loop plus a safety-net self-review.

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
        detail = (p.stderr or p.stdout)[-800:]
        return p.returncode == 0, detail
    except subprocess.TimeoutExpired:
        return False, "execution timed out"
    finally:
        os.unlink(path)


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
    calls = 0
    for attempt in range(MAX_CALLS):
        calls += 1
        reply = llm(messages)
        code = extract_code(reply)
        ok, detail = run_examples(code, examples)
        if ok:
            # The solution passes the example test. Do a safety-net self-review:
            # ask the model to scrutinize its own code for edge cases and return an
            # improved version. Only adopt it if it still passes the example test,
            # so we never regress below a working solution.
            if calls < MAX_CALLS:
                try:
                    review_msg = [
                        {"role": "user", "content": (
                            "Here is your proposed solution for the task. Carefully "
                            "review it for edge cases and subtle bugs (empty inputs, "
                            "boundary values, negative numbers, duplicates, and above "
                            "all the exact required return type, ordering, and value "
                            "format). If any fix is warranted, reply with the COMPLETE "
                            "corrected solution in a single ```python code block. "
                            "Otherwise reply with the same complete solution unchanged "
                            "in a single ```python code block.\n\n"
                            "Task:\n" + problem["prompt"] + "\n\n"
                            "Your current solution:\n```python\n" + code + "\n```"
                        )}
                    ]
                    r2 = llm(review_msg)
                    calls += 1
                    improved = extract_code(r2)
                    iok, _ = run_examples(improved, examples)
                    if iok:
                        return improved
                    # improved failed the example -> keep the original working one
                    return code
                except Exception:
                    return code
            return code
        if attempt == MAX_CALLS - 1:
            break
        messages.append({"role": "assistant", "content": reply})
        messages.append({
            "role": "user",
            "content": (
                "Your solution did not pass the example tests. Here is the failure:\n"
                f"```\n{detail}\n```\n"
                f"Please fix the function `{entry}`. Reconsider any subtle edge cases "
                "(empty inputs, boundary values, duplicates, negative numbers) and the "
                "exact required return type, ordering, and value format. Reply with the "
                "complete corrected solution in a single ```python code block."
            ),
        })
    return code
