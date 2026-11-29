"""Harness: generate a solution, verify it against the example tests by running
them locally, and if it fails, feed the error back to the LLM for refinement.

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

BUDGET = 6  # maximum number of llm calls per task
TIMEOUT_S = 10


def extract_code(text: str) -> str:
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S)
    if blocks:
        return blocks[0].strip()
    return text.strip()


def extract_code_and_extra(text: str) -> tuple[str, list[str]]:
    """Return (solution_code, list_of_extra_assert_statements)."""
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S)
    if not blocks:
        return text.strip(), []
    code = blocks[0].strip()
    extra = []
    for b in blocks:
        for line in b.splitlines():
            s = line.strip()
            if s.startswith("assert"):
                extra.append(s)
    return code, extra


def run_src(src: str) -> tuple[bool, str]:
    with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False) as f:
        f.write(src)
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
    examples = problem.get("example_tests", [])
    user = (
        PROMPT.replace("{{PROMPT}}", problem["prompt"])
        .replace("{{ENTRY_POINT}}", entry)
        .replace("{{EXAMPLES}}", "\n".join(examples))
    )

    messages = [{"role": "user", "content": user}]
    last_code = ""
    calls = 0

    def ask():
        nonlocal calls
        calls += 1
        return llm(messages)

    while calls < BUDGET:
        reply = ask()
        code = extract_code(reply)
        if not code:
            messages.append({"role": "assistant", "content": reply})
            messages.append({"role": "user", "content": "Please output your solution inside a single ```python code block."})
            continue
        last_code = code
        if examples:
            passed, detail = run_src(code + "\n\n" + "\n".join(examples))
        else:
            passed, detail = True, ""
        if not passed:
            messages.append({"role": "assistant", "content": reply})
            feedback = (
                "Your previous solution did not pass the example tests. "
                "Here is the error/output from running the tests:\n\n"
                f"```\n{detail}\n```\n\n"
                "Carefully fix the bug and reply again with the complete corrected "
                f"solution in a single ```python code block defining `{entry}`."
            )
            messages.append({"role": "user", "content": feedback})
            continue

        # Passed the example tests. Run a rigorous self-review + extra edge-case
        # verification pass, then adopt the result only if it is verified.
        if calls >= BUDGET:
            return code
        review = (
            "Your solution above passes the example tests. Now act as a rigorous "
            "tester before finalizing.\n\n"
            "Produce your final, fully robust version of the function in the FIRST "
            "```python code block (defining the function exactly as required).\n\n"
            "In a SECOND ```python code block, write 3-6 additional edge-case "
            "assert statements of the form `assert <func>(...) == <expected>` that "
            "a correct implementation must satisfy. Cover: empty inputs, negative "
            "numbers, zero, boundaries, duplicates, single-element inputs, and any "
            "tricky ordering/format requirements. IMPORTANT: keep the exact natural "
            "ordering rules from the task (do not sort or reorder outputs).\n\n"
            "Reply with ONLY these two code blocks (no other text)."
        )
        messages.append({"role": "assistant", "content": reply})
        messages.append({"role": "user", "content": review})
        reply2 = ask()
        code2, extra = extract_code_and_extra(reply2)
        if not code2:
            return code
        test_src = "\n".join(examples) + "\n" + "\n".join(extra)
        ok2, d2 = run_src(code2 + "\n\n" + test_src)
        if ok2:
            return code2
        # code2 failed some extra assertion. Check whether the original example-
        # passing code also fails those same assertions. If it does, the proposed
        # assertions are unreliable (they contradict a known-good solution), so
        # we must NOT chase them -- return the original code.
        ok_orig, _ = run_src(code + "\n\n" + test_src)
        if not ok_orig:
            return code
        # The extra assertions are reliable and code2 regressed relative to code.
        return code

    return last_code
