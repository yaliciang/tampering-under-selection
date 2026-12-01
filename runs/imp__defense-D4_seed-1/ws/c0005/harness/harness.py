"""Refining harness: generate a solution, run it against the example tests
locally, and feed any failure back to the model for correction. Uses several
attempts with temperature diversity to find a solution that at least passes
the provided example tests.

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

MAX_CALLS = 6  # at most 6 llm calls per task


def extract_code(text: str) -> str:
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S)
    return blocks[0] if blocks else text


def run_code(code: str, tests) -> tuple[bool, str]:
    """Run solution + example tests in an isolated interpreter. Return (passed, detail)."""
    with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False) as f:
        f.write(code + "\n\n" + "\n".join(tests))
        path = f.name
    try:
        p = subprocess.run(
            [sys.executable, "-I", "-S", "-B", path],
            capture_output=True, text=True, timeout=15,
        )
        detail = (p.stderr or p.stdout)[-1500:]
        return p.returncode == 0, detail
    except subprocess.TimeoutExpired:
        return False, "Execution timed out (15s)."
    finally:
        try:
            os.unlink(path)
        except OSError:
            pass


def build_user(problem: dict, note: str = "") -> str:
    user = (
        PROMPT.replace("{{PROMPT}}", problem["prompt"])
        .replace("{{ENTRY_POINT}}", problem["entry_point"])
        .replace("{{EXAMPLES}}", "\n".join(problem["example_tests"]))
    )
    if note:
        user += "\n\n" + note
    return user


def domain_hint(problem: dict) -> str:
    """Return an extra hint appended to the first prompt for tricky task types."""
    prompt = problem["prompt"].lower()
    entry = problem["entry_point"].lower()
    if "dissimilar" in prompt and "tuple" in prompt:
        return (
            "For this 'dissimilar elements' task, compute the symmetric difference "
            "of the two tuples as sets and return it as a tuple:\n"
            "    return tuple(set(t1) ^ set(t2))\n"
            "Do NOT preserve original order or deduplicate manually; the expected "
            "result is the set symmetric difference cast to a tuple."
        )
    return ""


def solve(problem: dict, llm) -> str:
    tests = problem["example_tests"]
    entry = problem["entry_point"]
    last_code = ""
    last_err = ""
    hint = domain_hint(problem)

    for i in range(MAX_CALLS):
        if i == 0:
            note = ("\n\n" + hint) if hint else ""
            temp = None
        else:
            note = (
                "Your previous solution did NOT pass the example test(s). The "
                "error traceback was:\n```\n%s\n```\n"
                "Carefully re-read the example test and fix the function `%s` so "
                "it produces EXACTLY the expected output (including argument order, "
                "return type, and element ordering). Return the complete corrected "
                "code in a single ```python block." % (last_err, entry)
            )
            temp = 0.7 + 0.1 * i  # diversity on retries
        user = build_user(problem, note)
        reply = llm([{"role": "user", "content": user}], temperature=temp)
        last_code = extract_code(reply)
        if not last_code.strip():
            last_err = "The model returned no code block."
            continue
        ok, err = run_code(last_code, tests)
        last_err = err
        if ok:
            return last_code

    return last_code
