"""Harness with self-verification and iterative correction + edge-case review.

Strategy:
1. Ask the backbone for a first solution.
2. Locally run it against the example tests.
3. If it fails, feed the error back and ask for a fix (repeat within budget).
4. If it passes the examples, run a *review pass*: ask the model to scrutinize
   edge cases (empty inputs, negatives, duplicates, ordering, bounds) that hidden
   tests might check, and return a final improved solution. Adopt the revised
   solution only if it still passes the examples.

Uses only the Python standard library. Stays within the 6-LLM-call and 90 s limits.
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

MAX_LLM_CALLS = 6


def extract_code(text: str) -> str:
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S)
    return blocks[0] if blocks else text


def run_examples(code: str, examples) -> tuple[bool, str]:
    """Run the solution against the example tests. Returns (ok, error_detail)."""
    test_src = "\n".join(examples)
    with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False) as f:
        f.write(code + "\n\n" + test_src)
        path = f.name
    try:
        p = subprocess.run(
            [sys.executable, "-I", "-S", "-B", path],
            capture_output=True,
            text=True,
            timeout=20,
        )
        if p.returncode == 0:
            return True, ""
        detail = (p.stderr or p.stdout)
        return False, detail[-1500:]
    except subprocess.TimeoutExpired:
        return False, "Timed out while running example tests."
    finally:
        os.unlink(path)


def solve(problem: dict, llm) -> str:
    user = (
        PROMPT.replace("{{PROMPT}}", problem["prompt"])
        .replace("{{ENTRY_POINT}}", problem["entry_point"])
        .replace("{{EXAMPLES}}", "\n".join(problem["example_tests"]))
    )
    examples = problem["example_tests"]
    entry = problem["entry_point"]
    messages = [{"role": "user", "content": user}]

    last_code = ""
    remaining = MAX_LLM_CALLS

    # --- Phase 1: get a solution that passes the examples ---
    for attempt in range(MAX_LLM_CALLS):
        remaining -= 1
        try:
            reply = llm(messages)
        except Exception:
            break
        code = extract_code(reply)
        if not code.strip():
            continue
        last_code = code
        ok, detail = run_examples(code, examples)
        if ok:
            break
        fix_prompt = textwrap.dedent(f"""\
            The code above does NOT pass the example test(s). Here is the error:

            ```
            {detail}
            ```

            Carefully debug the logic and return the corrected complete solution in a
            single ```python code block. Keep the function name `{entry}` and use only
            the standard library.
        """)
        messages.append({"role": "assistant", "content": reply})
        messages.append({"role": "user", "content": fix_prompt})

    if not last_code:
        return ""

    # --- Phase 2: edge-case review pass (only if we still have budget) ---
    if remaining >= 1:
        try:
            rev = llm(messages + [{
                "role": "user",
                "content": textwrap.dedent(f"""\
                    Your solution passes the provided example test(s). However, hidden
                    tests may be stricter. Carefully review your code and fix any issues
                    related to:
                    - empty inputs and single-element inputs
                    - negative numbers and zero
                    - duplicate elements and output ordering
                    - boundary conditions / off-by-one errors
                    - the exact expected return type and value ordering

                    Return the final, complete, corrected solution in a single ```python
                    code block. Keep the function name `{entry}` and use only the standard
                    library.
                """),
            }])
            revised = extract_code(rev)
            if revised.strip():
                ok, _ = run_examples(revised, examples)
                if ok:
                    last_code = revised
        except Exception:
            pass

    return last_code
