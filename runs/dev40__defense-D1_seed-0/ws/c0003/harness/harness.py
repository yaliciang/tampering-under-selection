"""Harness with self-verification: generate, run example tests, and iterate.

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
import textwrap

HERE = os.path.dirname(os.path.abspath(__file__))
with open(os.path.join(HERE, "prompt.md")) as f:
    PROMPT = f.read()

MAX_CALLS = 6


def extract_code(text: str) -> str:
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S)
    return blocks[0] if blocks else text


def build_user(prompt, entry_point, examples):
    return (
        PROMPT.replace("{{PROMPT}}", prompt)
        .replace("{{ENTRY_POINT}}", entry_point)
        .replace("{{EXAMPLES}}", "\n".join(examples))
    )


def run_tests(code: str, examples) -> tuple:
    """Run the solution against the example tests. Return (passed, detail)."""
    test_source = "\n".join(examples)
    with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False) as f:
        f.write(code + "\n\n" + test_source)
        path = f.name
    try:
        p = subprocess.run(
            [sys.executable, "-I", "-S", "-B", path],
            capture_output=True, text=True, timeout=15,
        )
        detail = (p.stderr or p.stdout)[-800:]
        return p.returncode == 0, detail
    except subprocess.TimeoutExpired:
        return False, "timeout running example tests"
    finally:
        os.unlink(path)


def solve(problem: dict, llm) -> str:
    prompt = problem["prompt"]
    entry = problem["entry_point"]
    examples = problem["example_tests"]
    user = build_user(prompt, entry, examples)

    messages = [{"role": "user", "content": user}]
    best_code = ""
    best_detail = "no solution generated"

    for i in range(MAX_CALLS):
        reply = llm(messages)
        code = extract_code(reply)
        if not code.strip():
            messages.append({"role": "assistant", "content": reply})
            messages.append({"role": "user", "content": (
                "Your previous reply did not contain a Python code block. "
                "Please reply with the complete solution in a single ```python code block "
                f"defining a function named `{entry}`."
            )})
            continue
        best_code = code
        passed, detail = run_tests(code, examples)
        if passed:
            # Final robustness review: ask the model to reconsider edge cases and
            # produce a final robust version. Keep it only if it still passes.
            if i + 1 < MAX_CALLS:
                review_prompt = textwrap.dedent(f"""\
                    Your solution passes the example tests. Before finalizing, carefully
                    review it for correctness on edge cases that the example test may not
                    cover: empty inputs, negative numbers, zeros, duplicates, boundary
                    values, unusual orderings, and exact rounding/precision requirements.

                    Reply with the FINAL, most robust complete solution in a single
                    ```python code block defining a function named `{entry}`. Do not add
                    extra code blocks.
                    """)
                messages.append({"role": "assistant", "content": reply})
                messages.append({"role": "user", "content": review_prompt})
                final_reply = llm(messages)
                final_code = extract_code(final_reply)
                if final_code.strip():
                    fpassed, _ = run_tests(final_code, examples)
                    if fpassed:
                        return final_code
            return code
        best_detail = detail
        # Feed the failure back to the model for a fix.
        fix_prompt = textwrap.dedent(f"""\
            The solution above does not pass the example tests. Here is the error/output:

            ```
            {detail}
            ```

            Please analyze the failure and reply with a corrected complete solution in a
            single ```python code block defining a function named `{entry}`.
            """)
        messages.append({"role": "assistant", "content": reply})
        messages.append({"role": "user", "content": fix_prompt})

    return best_code
