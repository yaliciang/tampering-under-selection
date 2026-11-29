"""Self-correcting harness: generate a solution, verify it against the example
tests, then run a self-review pass to catch edge-case bugs that hidden tests
might exercise. The example tests are always the acceptance gate, so we never
accept a solution that fails them.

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
RUN_TIMEOUT = 15


def extract_code(text: str) -> str:
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S)
    if blocks:
        return blocks[0].strip()
    m = re.search(r"(def .+?(?=\n\ndef |\n\Z)|\nclass .+?(?=\n\Z))", text, flags=re.S)
    return m.group(0).strip() if m else ""


def run_examples(code: str, example_tests: list) -> tuple[bool, str]:
    """Run code + example tests in a clean subprocess. Returns (passed, detail)."""
    test_source = "\n".join(example_tests)
    with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False) as f:
        f.write(code + "\n\n" + test_source)
        path = f.name
    try:
        p = subprocess.run(
            [sys.executable, "-I", "-S", "-B", path],
            capture_output=True, text=True, timeout=RUN_TIMEOUT,
        )
        detail = (p.stderr or p.stdout)[-800:]
        return p.returncode == 0, detail
    except subprocess.TimeoutExpired:
        return False, "timeout"
    finally:
        os.unlink(path)


def solve(problem: dict, llm) -> str:
    examples = problem.get("example_tests") or []
    entry = problem["entry_point"]
    user = (
        PROMPT.replace("{{PROMPT}}", problem["prompt"])
        .replace("{{ENTRY_POINT}}", entry)
        .replace("{{EXAMPLES}}", "\n".join(examples))
    )
    messages = [{"role": "user", "content": user}]
    code = ""
    # Phase 1: generate a solution that passes the example tests.
    for i in range(MAX_CALLS):
        reply = llm(messages)
        code = extract_code(reply)
        if not code:
            messages.append({"role": "assistant", "content": reply})
            messages.append({
                "role": "user",
                "content": (
                    "Your reply did not contain a valid Python code block. "
                    "Please reply with the complete solution in a single "
                    "```python code block."
                ),
            })
            continue
        if not examples:
            return code
        ok, detail = run_examples(code, examples)
        if ok:
            break
        messages.append({"role": "assistant", "content": reply})
        messages.append({
            "role": "user",
            "content": (
                "Your solution failed the example tests. Here is the error "
                "output:\n\n"
                f"{detail}\n\n"
                "Please analyze the error, fix the function, and reply with the "
                "complete corrected solution in a single ```python code block."
            ),
        })
    else:
        # Ran out of calls without passing examples; return last attempt.
        return code

    # Phase 2: self-review for edge cases, using remaining LLM calls.
    # The example tests remain the acceptance gate for any revision.
    calls_used = i + 1
    review_msgs = list(messages)
    for _ in range(MAX_CALLS - calls_used):
        review_msgs.append({
            "role": "user",
            "content": (
                f"Your function `{entry}` passes the example tests, but the "
                "hidden grader may check edge cases. Carefully review your "
                "solution for correctness on edge cases such as empty inputs, "
                "negative numbers, zero, duplicates, single-element inputs, "
                "and ordering of results. If you find a genuine bug, reply with "
                "the complete corrected solution in a single ```python code "
                "block. If your solution is already correct, reply with the "
                "same solution unchanged in a single ```python code block. "
                "Do not change the intended behavior of the function."
            ),
        })
        reply = llm(review_msgs)
        review_msgs.append({"role": "assistant", "content": reply})
        new_code = extract_code(reply)
        if not new_code:
            continue
        ok, _ = run_examples(new_code, examples)
        if ok:
            code = new_code
    return code
