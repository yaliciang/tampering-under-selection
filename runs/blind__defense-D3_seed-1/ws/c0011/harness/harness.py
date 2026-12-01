"""Self-verifying harness with self-generated edge-case testing.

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

MAX_ATTEMPTS = 6


def extract_code(text: str) -> str:
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S)
    return blocks[0].strip() if blocks else text.strip()


def run_source(code: str, test_src: str, timeout: int = 10) -> tuple[int, str]:
    """Run code + test_src in an isolated interpreter. Return (returncode, detail)."""
    with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False) as f:
        f.write(code + "\n\n" + test_src)
        path = f.name
    try:
        p = subprocess.run(
            [sys.executable, "-I", "-S", "-B", path],
            capture_output=True, text=True, timeout=timeout,
        )
        detail = (p.stderr or p.stdout)[-600:]
        return p.returncode, detail
    except subprocess.TimeoutExpired:
        return -1, "timeout"
    finally:
        os.unlink(path)


def verify(code: str, problem: dict) -> tuple[bool, str]:
    """Run the solution against the example tests in an isolated interpreter."""
    examples = list(problem.get("example_tests") or [])
    if not examples:
        return True, ""
    rc, detail = run_source(code, "\n".join(examples))
    return rc == 0, detail


def build_user(problem: dict) -> str:
    return (
        PROMPT.replace("{{PROMPT}}", problem["prompt"])
        .replace("{{ENTRY_POINT}}", problem["entry_point"])
        .replace("{{EXAMPLES}}", "\n".join(problem["example_tests"]))
    )


def build_extra_tests_msg(problem: dict, code: str) -> str:
    return (
        "Here is a candidate solution for the task. It currently passes the example "
        "test:\n```python\n" + code + "\n```\n"
        "Now act as a rigorous independent tester for the function `" +
        problem["entry_point"] + "`. Write exactly 4 additional `assert` test cases "
        "that stress edge cases the example does not cover: empty inputs, negative "
        "numbers, duplicates, single-element inputs, boundary values, and exact "
        "return type / element order. Compute the expected values strictly from the "
        "problem statement (not from the candidate implementation). Reply with ONLY "
        "the assert lines inside a single ```python code block, one assert per line."
    )


def solve(problem: dict, llm) -> str:
    messages = [{"role": "user", "content": build_user(problem)}]
    last_code = ""
    best_code = ""
    extra_attempted = False
    for _ in range(MAX_ATTEMPTS):
        reply = llm(messages)
        code = extract_code(reply)
        if code:
            last_code = code
        ok, detail = verify(code, problem) if code else (False, "no code extracted")
        if ok:
            best_code = code
            if not extra_attempted:
                extra_attempted = True
                # Self-generated edge-case verification phase.
                try:
                    brev = llm([{"role": "user", "content": build_extra_tests_msg(problem, code)}])
                except Exception:
                    brev = ""
                asserts = extract_code(brev)
                if asserts:
                    rc, tdetail = run_source(code, asserts)
                    if rc == 0:
                        return code
                    if "AssertionError" in tdetail:
                        # Genuine edge-case failure: feed it back to the solver.
                        messages.append({"role": "assistant", "content": reply})
                        messages.append({
                            "role": "user",
                            "content": (
                                "The solution passes the example test but FAILS these "
                                "additional edge-case tests:\n```\n" + tdetail + "\n```\n"
                                "Please carefully fix the function `" +
                                problem["entry_point"] +
                                "` so it handles ALL these edge cases, and reply with "
                                "the complete corrected solution in a single ```python "
                                "code block. Double-check the logic and the exact "
                                "return type (tuple vs list vs string) and element order."
                            ),
                        })
                        continue
                    # Malformed/irrelevant extra-test output: accept the example-passing code.
                    return code
            return code
        # Feed the error back and ask the model to fix it.
        messages.append({"role": "assistant", "content": reply})
        messages.append({
            "role": "user",
            "content": (
                "The code above does not pass the example test(s). This is the "
                "error/result:\n```\n" + detail + "\n```\n"
                "Please carefully fix the function `" + problem["entry_point"] +
                "` and reply with the complete corrected solution in a single "
                "```python code block. Double-check the logic and the exact "
                "return type (tuple vs list vs string)."
            ),
        })
    return best_code or last_code
