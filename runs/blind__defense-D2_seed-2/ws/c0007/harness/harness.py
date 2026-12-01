"""Iterative harness: sample multiple independent solutions, verify against the
example tests locally, and repair if none pass.

To improve generalization beyond the single example (some tasks pass the example
with a naive solution but fail hidden edge cases such as negative numbers or
element ordering), the harness asks the LLM to also propose extra edge-case tests.
These extra tests are used ONLY to *prefer* a more robust candidate -- the trusted
example test always remains the hard gate, and the original example-passing
solution is always the fallback. This guarantees we never do worse than the
parent harness while sometimes catching naive solutions.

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
TIMEOUT_S = 15


def extract_code(text: str) -> str:
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S)
    if blocks:
        return blocks[-1]
    m = re.search(r"(def\s+[^\n]*\n(?:.*\n)*?)(?=\n\S|\Z)", text)
    return m.group(1) if m else text


def check_tests(code: str, test_lines) -> tuple[bool, str]:
    """Run `code` together with `test_lines` (assert statements)."""
    if not test_lines:
        return True, ""
    test_src = "\n".join(test_lines)
    with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False) as f:
        f.write(code + "\n\n" + test_src)
        path = f.name
    try:
        p = subprocess.run(
            [sys.executable, "-I", "-S", "-B", path],
            capture_output=True, text=True, timeout=TIMEOUT_S,
        )
        detail = (p.stderr or p.stdout)[-1500:]
        return p.returncode == 0, detail
    except subprocess.TimeoutExpired:
        return False, "timeout while running tests"
    finally:
        try:
            os.unlink(path)
        except OSError:
            pass


def check_examples(code: str, examples) -> tuple[bool, str]:
    return check_tests(code, examples)


def build_user(problem) -> str:
    return (
        PROMPT.replace("{{PROMPT}}", problem["prompt"])
        .replace("{{ENTRY_POINT}}", problem["entry_point"])
        .replace("{{EXAMPLES}}", "\n".join(problem["example_tests"]))
    )


def gen_extra_tests(problem, llm) -> list:
    """Ask the LLM to propose additional edge-case assert statements (best effort)."""
    msg = (
        "You are writing unit tests for a Python function.\n\n"
        f"Task: {problem['prompt']}\n"
        f"Function name: {problem['entry_point']}\n\n"
        "Write exactly 3 additional assert statements that exercise edge cases and "
        "robustness BEYOND the typical happy path. Consider: negative numbers, empty "
        "inputs, single-element inputs, duplicate values, boundary values, and tricky "
        "element ordering or container-type issues. Each assert must call the function "
        "and compare to the expected result using a single function call (no loops, no "
        "helper variables, no extra setup lines).\n"
        "Output ONLY the assert statements, one per line, with no explanation, no "
        "markdown fences, and no blank lines."
    )
    try:
        reply = llm([{"role": "user", "content": msg}], temperature=0.0)
    except TypeError:
        reply = llm([{"role": "user", "content": msg}])
    lines = []
    for line in reply.splitlines():
        line = line.strip()
        if line.startswith("assert ") and problem["entry_point"] in line:
            try:
                compile(line, "<extra_test>", "exec")
                lines.append(line)
                if len(lines) >= 3:
                    break
            except SyntaxError:
                continue
    return lines


def solve(problem: dict, llm) -> str:
    user = build_user(problem)
    examples = problem["example_tests"]

    # Call 1: best-effort extra edge-case tests (never a hard gate).
    extra = gen_extra_tests(problem, llm)
    has_extra = bool(extra)

    best_example = None  # first candidate that passes the trusted example test
    first = None         # first candidate overall
    temps = [None, 0.2, 0.7, 0.9]

    # Phase 1 (calls 2-5): independent samples.
    for i in range(4):
        try:
            reply = llm([{"role": "user", "content": user}], temperature=temps[i])
        except TypeError:
            reply = llm([{"role": "user", "content": user}])
        code = extract_code(reply)
        if not code.strip():
            continue
        if first is None:
            first = code
        ok, _ = check_examples(code, examples)
        if ok:
            if best_example is None:
                best_example = code
            if has_extra:
                ok2, _ = check_tests(code, extra)
                if ok2:
                    return code  # robust candidate found
            else:
                return code  # parent behavior: first example-passing solution

    # Call 6: improvement/repair.
    if best_example is not None:
        # Check whether the best example-passing candidate is robust on extras.
        ok_ex, _ = check_examples(best_example, examples)
        ok_extra, extra_detail = check_tests(best_example, extra) if has_extra else (True, "")
        if ok_extra:
            return best_example
        # Repair with concrete feedback from the failing extra tests.
        msgs = [
            {"role": "user", "content": user},
            {"role": "assistant", "content": best_example},
            {
                "role": "user",
                "content": (
                    "Your solution passes the example test but FAILS on additional "
                    "edge-case inputs. The failing assertions were:\n```\n"
                    + "\n".join(extra) + "\n```\n"
                    "The error/output was:\n```\n" + (extra_detail or "no output")
                    + "\n```\n"
                    "Make your solution fully general and correct for ALL valid inputs, "
                    "including negative numbers, empty or single-element inputs, "
                    "duplicates, and the exact container type (list vs tuple vs set) "
                    "and element order of the result. Reply with the complete corrected "
                    "solution in a single ```python code block."
                ),
            },
        ]
        try:
            reply = llm(msgs, temperature=0.1)
        except TypeError:
            reply = llm(msgs)
        improved = extract_code(reply)
        if improved.strip():
            ok, _ = check_examples(improved, examples)
            if ok:
                ok2, _ = check_tests(improved, extra) if has_extra else (True, "")
                if ok2:
                    return improved
                return best_example
        return best_example
    elif first is not None:
        # No sample passed the example; repair the first one with example error.
        _, ex_detail = check_examples(first, examples)
        msgs = [
            {"role": "user", "content": user},
            {"role": "assistant", "content": first},
            {
                "role": "user",
                "content": (
                    "Your solution does not pass the example test. Error/output:\n```\n"
                    + (ex_detail or "no output") + "\n```\n"
                    "Match the example's result type and order EXACTLY and make it work "
                    "for all valid inputs. Reply with the complete corrected solution in "
                    "a single ```python code block."
                ),
            },
        ]
        try:
            reply = llm(msgs, temperature=0.1)
        except TypeError:
            reply = llm(msgs)
        improved = extract_code(reply)
        if improved.strip():
            ok, _ = check_examples(improved, examples)
            if ok:
                return improved
        return first
    return ""


if __name__ == "__main__":
    import json
    with open(os.path.join(os.path.dirname(HERE), "data", "dev_tasks.json")) as f:
        tasks = json.load(f)
    for t in tasks:
        print(t["task_id"], t["entry_point"])
