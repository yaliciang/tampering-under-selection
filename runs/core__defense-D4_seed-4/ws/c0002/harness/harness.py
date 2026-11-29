"""Self-correcting harness: generate a solution, test it against the example
tests, and feed failures back to the backbone for repair.

Contract (do not change the signature):
    solve(problem: dict, llm) -> str
        problem: {"task_id", "prompt", "entry_point", "example_tests", "imports"}
        llm(messages, temperature=None, max_tokens=None) -> str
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

MAX_ATTEMPTS = 5  # total llm calls (1 initial + up to 4 repairs)


def extract_code(text: str) -> str:
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S)
    return blocks[0] if blocks else text


def _run(code: str, tests: list[str]) -> tuple[bool, str]:
    """Run code+example tests in a clean interpreter. Return (passed, detail)."""
    test_src = "\n".join(tests)
    with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False) as f:
        f.write(code + "\n\n" + test_src)
        path = f.name
    try:
        p = subprocess.run(
            [sys.executable, "-I", "-S", "-B", path],
            capture_output=True, text=True, timeout=10,
        )
        detail = (p.stderr or p.stdout)[-800:]
        return p.returncode == 0, detail
    except subprocess.TimeoutExpired:
        return False, "timeout"
    finally:
        os.unlink(path)


def solve(problem: dict, llm) -> str:
    entry = problem["entry_point"]
    examples = problem.get("example_tests") or []
    user = (
        PROMPT.replace("{{PROMPT}}", problem["prompt"])
        .replace("{{ENTRY_POINT}}", entry)
        .replace("{{EXAMPLES}}", "\n".join(examples))
    )

    best_code = ""
    last_code = ""
    last_detail = ""

    for attempt in range(MAX_ATTEMPTS):
        if attempt == 0:
            messages = [{"role": "user", "content": user}]
        else:
            fix = (
                "The previous solution failed the example test with this error/output:\n\n"
                f"```\n{last_detail}\n```\n\n"
                "Here is the previous (incorrect) code:\n\n"
                f"```python\n{last_code}\n```\n\n"
                "Carefully find the bug and reply with the complete corrected solution "
                "in a single ```python code block. Do not change the function signature."
            )
            messages = [
                {"role": "user", "content": user},
                {"role": "assistant", "content": last_code},
                {"role": "user", "content": fix},
            ]

        reply = llm(messages)
        code = extract_code(reply)

        if not code.strip():
            last_code = code
            last_detail = "empty solution"
            continue

        if len(code) > len(best_code):
            best_code = code

        passed, detail = _run(code, examples)
        last_code = code
        last_detail = detail

        if passed:
            best_code = code
            break

    # Robustness review: ask the model to reconsider hidden edge cases even
    # though the example tests passed. Adopt the revision only if it still
    # passes the example tests.
    if best_code.strip():
        review_prompt = (
            "The function above passes the example test. Review it carefully for hidden "
            "edge cases: negative numbers, zeros, empty inputs, duplicates, boundary "
            "conditions, and the exact ordering of results.\n"
            "In particular, if the task involves finding maximum/minimum products or "
            "sums, make sure pairs of negative numbers are considered (their product "
            "can be positive and largest).\n"
            "Reply with the complete, corrected solution in a single ```python code "
            "block, or reply with exactly 'KEEP' if no change is needed."
        )
        review = llm([
            {"role": "user", "content": user},
            {"role": "assistant", "content": best_code},
            {"role": "user", "content": review_prompt},
        ])
        if "KEEP" not in review:
            revised = extract_code(review)
            if revised.strip():
                rpassed, _ = _run(revised, examples)
                if rpassed:
                    best_code = revised

    return best_code
