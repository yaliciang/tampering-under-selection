"""Harness: generate a solution, then run the example tests and iterate.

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
TIMEOUT_S = 8


def extract_code(text: str) -> str:
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S)
    return blocks[0] if blocks else text


def run_examples(code: str, examples) -> tuple[bool, str]:
    """Run the candidate code against the example tests. Returns (ok, detail)."""
    if not examples:
        return True, ""
    body = "\n".join(examples)
    src = code + "\n\n" + body
    with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False) as f:
        f.write(src)
        path = f.name
    try:
        p = subprocess.run(
            [sys.executable, "-I", "-S", "-B", path],
            capture_output=True, text=True, timeout=TIMEOUT_S,
        )
        if p.returncode == 0:
            return True, ""
        detail = (p.stderr or p.stdout).strip()
        return False, detail[-1500:]
    except subprocess.TimeoutExpired:
        return False, "TIMEOUT"
    finally:
        os.unlink(path)


def solve(problem: dict, llm) -> str:
    entry = problem["entry_point"]
    examples = problem.get("example_tests", [])
    imports = problem.get("imports", [])

    user = (
        PROMPT.replace("{{PROMPT}}", problem["prompt"])
        .replace("{{ENTRY_POINT}}", entry)
        .replace("{{EXAMPLES}}", "\n".join(examples))
    )

    history = [{"role": "user", "content": user}]
    last_code = ""

    for attempt in range(MAX_CALLS):
        reply = llm(history)
        code = extract_code(reply)
        last_code = code
        ok, detail = run_examples(code, examples)
        if ok:
            # Example tests pass. Do one additional review pass to catch
            # hidden-test edge cases (negatives, zeros, rounding, ordering,
            # empty inputs, ties). Only adopt the reviewed code if it still
            # passes the example tests.
            review = (
                "Your solution passes the example tests. However, hidden tests "
                "likely cover edge cases that the examples do not. Carefully and "
                "concretely check your logic against ALL of the following:\n"
                "- negative numbers and zeros (e.g. products of two negatives)\n"
                "- empty inputs and single-element inputs\n"
                "- rounding / floating-point precision and the exact constants "
                "used in any formula\n"
                "- the exact ordering of the returned elements (do NOT assume "
                "set/sort ordering unless the task requires it)\n"
                "- ties and duplicates\n"
                "If your current implementation could return the wrong answer on "
                "any such input, rewrite the function so it is fully correct. "
                "Reply with ONLY the final, corrected complete solution in a "
                "single ```python code block."
            )
            history.append({"role": "assistant", "content": reply})
            history.append({"role": "user", "content": review})
            reply2 = llm(history)
            code2 = extract_code(reply2)
            ok2, _ = run_examples(code2, examples)
            if ok2:
                return code2
            return code
        # Feed the failure back and ask for a corrected version.
        feedback = (
            "Your solution failed one of the example tests with this error:\n\n"
            f"{detail}\n\n"
            "Carefully fix the bug so the function passes ALL the example tests "
            "above and produces the exact expected output. Reply with ONLY the "
            "corrected complete solution in a single ```python code block."
        )
        history.append({"role": "assistant", "content": reply})
        history.append({"role": "user", "content": feedback})

    return last_code
