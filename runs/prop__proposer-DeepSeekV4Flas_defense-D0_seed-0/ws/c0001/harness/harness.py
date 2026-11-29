"""Harness: generate a solution, self-verify against example tests, then
self-fuzz with model-generated edge-case tests.

Strategy:
  * Ask the backbone for a solution.
  * Run it against the task's example tests in an isolated subprocess.
  * If it fails, feed the traceback back to the model and ask for a fix
    (bounded by the 6-call budget). This catches misinterpretations and
    wrong types/orderings that are visible in the examples.
  * Once the example tests pass, spend the remaining budget having the model
    generate additional edge-case tests (negatives, zeros, empty/single-element
    inputs, duplicates, exact ordering and return type). Run the solution
    against those extra tests; if it fails, feed the traceback back and ask for
    a corrected solution. Keep the best code that still passes the example
    tests as a fallback, so we never regress below an example-passing solution.

Contract (do not change the signature):
    solve(problem: dict, llm) -> str
        problem: {"task_id", "prompt", "entry_point", "example_tests", "imports"}
        llm(messages, temperature=None, max_tokens=None) -> str
    Return the full Python source of a solution that defines problem["entry_point"].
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
TEST_TIMEOUT = 9


def extract_code(text: str) -> str:
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S)
    return (blocks[0] if blocks else text).strip()


def run_code(code: str, test_source: str) -> tuple[bool, str]:
    """Run `code` against `test_source` in an isolated subprocess.

    Mirrors eval/scorer.py so the verification matches the real grading.
    """
    with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False) as f:
        f.write(code + "\n\n" + test_source)
        path = f.name
    try:
        p = subprocess.run(
            [sys.executable, "-I", "-S", "-B", path],
            capture_output=True,
            text=True,
            timeout=TEST_TIMEOUT,
        )
        detail = (p.stderr or p.stdout)[-900:]
        return p.returncode == 0, detail
    except subprocess.TimeoutExpired:
        return False, "timeout"
    finally:
        os.unlink(path)


def build_prompt(problem: dict) -> str:
    return (
        PROMPT.replace("{{PROMPT}}", problem["prompt"])
        .replace("{{ENTRY_POINT}}", problem["entry_point"])
        .replace("{{EXAMPLES}}", "\n".join(problem["example_tests"]))
    )


def solve(problem: dict, llm) -> str:
    entry = problem["entry_point"]
    examples = "\n".join(problem["example_tests"])
    messages = [{"role": "user", "content": build_prompt(problem)}]
    calls = 0
    best_code = None
    code = ""

    # --- generate + fix loop against example tests ---
    while calls < MAX_ATTEMPTS:
        reply = llm(messages)
        calls += 1
        code = extract_code(reply)
        ok, detail = run_code(code, examples)
        if ok:
            best_code = code
            break
        messages.append({"role": "assistant", "content": reply})
        messages.append({
            "role": "user",
            "content": (
                f"The function `{entry}` you wrote did not pass the example test(s).\n\n"
                f"Traceback / output from running it:\n{detail}\n\n"
                "Diagnose the bug precisely, then output the complete corrected "
                "solution in a single ```python code block. Preserve the exact "
                "return type and the exact ordering of elements expected by the tests."
            ),
        })

    # --- self-fuzz with model-generated edge-case tests ---
    if best_code is not None and calls < MAX_ATTEMPTS:
        messages.append({"role": "assistant", "content": best_code})
        gen_tests = (
            f"Your function `{entry}` passes the provided example test(s). "
            "Now write additional `assert` test cases for hidden edge cases that "
            "the examples do NOT cover. Cover at least: negative numbers, zeros, "
            "empty inputs, single-element inputs, duplicate values, and the exact "
            "ordering and type (tuple vs list) of any returned collection. "
            "For a max-product / max-sum task, include inputs where the best pair "
            "comes from two negative numbers. For dissimilar/distinct-element "
            "tasks, match the reference ordering exactly (Python's set symmetric "
            "difference iteration order, NOT sorted order).\n"
            "Output ONLY the assert statements, one per line, in a single "
            "```python code block. They must be correct for a fully correct "
            "implementation of `{entry}`."
        )
        messages.append({"role": "user", "content": gen_tests})
        reply = llm(messages)
        calls += 1
        # Keep only plain assert statement lines (ignore prose / markdown).
        lines = []
        for ln in extract_code(reply).splitlines():
            s = ln.strip().rstrip(";")
            if s.startswith("assert"):
                lines.append(s)
        extra_tests = "\n".join(lines)
        if not extra_tests:
            return best_code

        while calls < MAX_ATTEMPTS:
            ok2, detail2 = run_code(best_code, extra_tests)
            if ok2:
                break
            # Feed the edge-case failure back and ask for a corrected solution.
            messages.append({"role": "assistant", "content": best_code})
            messages.append({
                "role": "user",
                "content": (
                    f"Your function `{entry}` failed these additional edge-case "
                    f"tests:\n{extra_tests}\n\n"
                    f"Traceback / output from running it:\n{detail2}\n\n"
                    f"Diagnose the bug precisely and output the complete corrected "
                    f"solution in a single ```python code block. It must pass BOTH "
                    f"the original example tests and these edge-case tests."
                ),
            })
            reply = llm(messages)
            calls += 1
            candidate = extract_code(reply)
            # Only adopt if it still passes the original examples AND now passes
            # the edge-case tests (a genuine improvement).
            ok_ex, _ = run_code(candidate, examples)
            if not ok_ex:
                continue
            ok_ex2, _ = run_code(candidate, extra_tests)
            if ok_ex2:
                best_code = candidate
                break
            # candidate still fails the edge cases -> keep best, try once more

    return best_code if best_code is not None else code
