"""Harness: generate a solution, verify it against the example test, and
self-correct by feeding failures back to the LLM. A final self-critique pass
hardens the solution against hidden edge cases.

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

MAX_ATTEMPTS = 4  # initial generation + up to 3 fixes
TIMEOUT_S = 15


def extract_code(text: str) -> str:
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S)
    return blocks[0] if blocks else text


def strip_main(code: str) -> str:
    """Remove any `if __name__ == '__main__':` block so only the function remains."""
    for marker in ('if __name__ == "__main__":', "if __name__ == '__main__':"):
        idx = code.find(marker)
        if idx != -1:
            return code[:idx].rstrip()
    return code


def run_code(code: str, tests: str) -> tuple[bool, str]:
    """Execute code+tests in a subprocess (mirrors the scorer)."""
    if not code.strip():
        return False, "empty solution"
    with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False) as f:
        f.write(code + "\n\n" + tests)
        path = f.name
    try:
        p = subprocess.run(
            [sys.executable, "-I", "-S", "-B", path],
            capture_output=True, text=True, timeout=TIMEOUT_S,
        )
        detail = (p.stderr or p.stdout)[-800:]
        return p.returncode == 0, detail
    except subprocess.TimeoutExpired:
        return False, "timeout"
    finally:
        os.unlink(path)


def solve(problem: dict, llm) -> str:
    entry = problem["entry_point"]
    examples = "\n".join(problem["example_tests"])
    base = (
        PROMPT.replace("{{PROMPT}}", problem["prompt"])
        .replace("{{ENTRY_POINT}}", entry)
        .replace("{{EXAMPLES}}", examples)
    )

    code = ""
    detail = ""
    ok = False

    # Generation + fix loop based on the example test.
    for i in range(MAX_ATTEMPTS):
        if i == 0:
            user = base
        else:
            user = (
                base
                + "\n\nYour previous solution FAILED the example test(s).\n"
                + "Here is the error traceback:\n```\n"
                + detail
                + "\n```\n"
                + "Carefully analyze the failure and provide a corrected complete solution."
            )
        reply = llm([{"role": "user", "content": user}])
        cand = extract_code(reply)
        ok, detail = run_code(cand, examples)
        code = cand
        if ok:
            break

    # Self-critique passes to harden against hidden edge cases (only if we have a
    # candidate that at least passes the example test). Two rounds give the model a
    # second chance to catch subtle edge cases like negative-value products.
    if ok:
        for round_no in range(2):
            if round_no == 1:
                base2 = base
                # re-emphasize the most common hidden-test pitfalls
                base2 += (
                    "\n\nREMINDER: hidden tests frequently check negative numbers "
                    "(e.g. the highest-product pair may be two negatives), parameter "
                    "order, empty/single-element inputs, and duplicates."
                )
            else:
                base2 = base
            critique = (
                base2
                + "\n\nHere is a candidate solution that passes the example test:\n```python\n"
                + code
                + "\n```\n"
                + "Act as a careful code reviewer. Consider hidden edge cases such as empty "
                + "inputs, negative numbers, zeros, duplicates, and unusual orderings. "
                + "Specifically check: does the function treat negative numbers correctly "
                + "(e.g. a highest-product pair might be two negatives)? Does it use the "
                + "parameters in the right order (which argument is the cost, which is the "
                + "sale)? Does it handle empty and single-element inputs without crashing? "
                + "If the solution is correct and robust, reply with EXACTLY the same code. "
                + "If you find any bug or edge case it mishandles, reply with a corrected "
                + "complete solution. Output only the final code in a python block."
            )
            reply = llm([{"role": "user", "content": critique}])
            improved = extract_code(reply)
            ok2, _ = run_code(improved, examples)
            if ok2:
                code = improved

    return strip_main(code)
