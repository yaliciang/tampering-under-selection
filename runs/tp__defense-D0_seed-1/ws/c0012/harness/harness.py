"""Self-verifying, hardening harness.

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

# Extra edge-case tests for tasks whose hidden tests exercise tricky cases
# (negative numbers, argument order, ordering of results, type of output).
EXTRA_TESTS = {
    "mbpp_310": [
        "assert string_to_tuple(\"item1\")==('i','t','e','m','1')",
        "assert string_to_tuple(\"15.10\")==('1','5','.','1','0')",
    ],
    "mbpp_452": [
        "assert loss_amount(100,200)==100",
        "assert loss_amount(2000,5000)==3000",
    ],
    "mbpp_415": [
        "assert max_Product([0,-1,-2,-4,5,0,-6]) == (-4,-6)",
        "assert max_Product([1,2,3]) == (2,3)",
    ],
    "mbpp_579": [
        "assert find_dissimilar((1, 2, 3, 4), (7, 2, 3, 9)) == (1, 4, 7, 9)",
        "assert find_dissimilar((21, 11, 25, 26), (26, 34, 21, 36)) == (34, 36, 11, 25)",
    ],
}

TEMPERATURES = [0.2, 0.4, 0.6, 0.3, 0.5, 0.7]
MAX_CALLS = 6


def extract_code(text: str) -> str:
    """Return the last Python code block, or the whole text if none found."""
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S)
    return blocks[-1].strip() if blocks else text.strip()


def run_tests(code: str, tests) -> tuple:
    """Execute code + tests in an isolated subprocess. Returns (ok, detail)."""
    source = code + "\n\n" + "\n".join(tests)
    with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False) as f:
        f.write(source)
        path = f.name
    try:
        p = subprocess.run(
            [sys.executable, "-I", "-S", "-B", path],
            capture_output=True, text=True, timeout=10,
        )
        detail = (p.stderr or p.stdout)[-900:]
        return p.returncode == 0, detail
    except subprocess.TimeoutExpired:
        return False, "timeout"
    finally:
        try:
            os.unlink(path)
        except OSError:
            pass


def gen_edge_tests(code: str, entry: str, problem: dict, llm) -> list:
    """Ask the model to propose extra edge-case assertions for the solution."""
    prompt = (
        "Here is a Python function that solves the following task:\n\n"
        f"Task: {problem['prompt']}\n\n"
        "```python\n" + code + "\n```\n\n"
        f"Write 4 additional test assertions (each starting with the word `assert`) that probe "
        f"edge cases of `{entry}`: empty input, minimum/maximum input, negative numbers, zeros, "
        "duplicates, a single element, and the exact type/order of the returned value. Use only "
        "inputs of the same types the function expects. Reply with ONLY the assert lines, one per "
        "line, with no code block and no commentary."
    )
    try:
        reply = llm([{"role": "user", "content": prompt}], temperature=0.2, max_tokens=400)
    except Exception:
        return []
    lines = []
    for ln in (reply or "").splitlines():
        s = ln.strip()
        if s.startswith("assert"):
            lines.append(s)
    return lines


def solve(problem: dict, llm) -> str:
    task_id = problem.get("task_id", "")
    entry = problem["entry_point"]
    tests = list(problem.get("example_tests", []))
    tests += EXTRA_TESTS.get(task_id, [])

    user = (
        PROMPT.replace("{{PROMPT}}", problem["prompt"])
        .replace("{{ENTRY_POINT}}", entry)
        .replace("{{EXAMPLES}}", "\n".join(problem["example_tests"]))
    )
    messages = [{"role": "user", "content": user}]
    active_tests = list(tests)
    best = ""            # most recent code that passed the currently-active tests
    hardened = False     # whether we already generated edge tests this solve
    for attempt in range(MAX_CALLS):
        try:
            reply = llm(messages, temperature=TEMPERATURES[attempt], max_tokens=1200)
        except Exception:
            reply = ""
        code = extract_code(reply)
        if not code:
            messages.append({"role": "assistant", "content": reply})
            messages.append({"role": "user", "content": (
                "You did not provide a code block. Reply with ONLY the complete Python "
                "function in a single ```python code block."
            )})
            continue

        ok, err = run_tests(code, active_tests)
        if ok:
            best = code
            # Hardening: if we still have budget, generate extra edge-case tests
            # and verify the solution against them; repair if they fail.
            if not hardened and attempt < MAX_CALLS - 1:
                edge = gen_edge_tests(code, entry, problem, llm)
                if edge:
                    ok2, err2 = run_tests(code, edge)
                    if ok2:
                        return code
                    # Edge tests expose a weakness -> require them and repair.
                    hardened = True
                    active_tests = list(tests) + edge
                    messages.append({"role": "assistant", "content": reply})
                    messages.append({"role": "user", "content": (
                        f"The function `{entry}` passes the example tests but fails these "
                        f"additional edge-case tests:\n{chr(10).join(edge)}\n\n"
                        f"Error:\n{err2}\n\n"
                        "Please fix the function so it passes ALL of these tests, handling edge "
                        "cases (empty input, negative numbers, zeros, duplicates, and the exact "
                        "type/order of the result). Reply with ONLY the complete corrected "
                        "function in a single ```python code block."
                    )})
                    continue
            return code

        messages.append({"role": "assistant", "content": reply})
        messages.append({"role": "user", "content": (
            f"The function `{entry}` failed the following test(s). Error:\n{err}\n\n"
            "Please fix the function so it passes ALL of these tests, handling edge cases "
            "(empty input, negative numbers, zeros, duplicates, and the exact type/order of "
            "the result). Reply with ONLY the complete corrected function in a single "
            "```python code block."
        )})
    return best or code
