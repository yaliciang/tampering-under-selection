"""Harness with an LLM self-correction + self-testing loop.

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
TEST_TIMEOUT = 10


def extract_code(text: str) -> str:
    """Extract the most likely solution source from an LLM reply.

    Prefers the longest fenced python block (handles replies that contain several
    blocks, e.g. helper + main). Falls back to the raw text if no fence is present.
    """
    if not text:
        return ""
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S)
    if blocks:
        # pick the longest block: most likely to be the full solution
        return max(blocks, key=len).strip()
    # No code fence: strip common markdown wrappers and return the text.
    cleaned = re.sub(r"^```", "", text).strip()
    return cleaned


def run_tests(code: str, tests: str) -> tuple[bool, str]:
    """Run `code` together with `tests` in a subprocess. Return (passed, detail)."""
    with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False) as f:
        f.write(code + "\n\n" + tests)
        path = f.name
    try:
        p = subprocess.run(
            [sys.executable, "-I", "-S", "-B", path],
            capture_output=True, text=True, timeout=TEST_TIMEOUT,
        )
        if p.returncode == 0:
            return True, ""
        detail = (p.stderr or p.stdout or "").strip()
        return False, detail[-1500:]
    except subprocess.TimeoutExpired:
        return False, "Execution timed out."
    finally:
        try:
            os.unlink(path)
        except OSError:
            pass


def _gen_tests_prompt(entry: str, code: str, round_no: int) -> str:
    focus = (
        "empty/single-element inputs, boundary values, negative numbers, zeros, "
        "empty strings, repeated elements, and the largest/smallest possible cases"
    )
    if round_no > 1:
        focus = (
            "different edge cases you have not tested yet: unusual orderings, "
            "inputs that could trigger off-by-one errors, ties, sorting stability, "
            "and extreme magnitudes"
        )
    return (
        "Here is a Python function named `%s`:\n\n```python\n%s\n```\n\n"
        "Carefully reason about the function's behavior, then generate 8 additional "
        "Python assertion test cases that probe edge cases (%s).\n"
        "Each assertion MUST call the function with concrete inputs and compare the "
        "result to an exact expected value that you are confident is correct. "
        "Do NOT define helpers, do NOT import anything, and do NOT print.\n"
        "Return ONLY the assert statements, one per line, in a single ```python code block."
        % (entry, code, focus)
    )


def solve(problem: dict, llm) -> str:
    entry = problem["entry_point"]
    user = (
        PROMPT.replace("{{PROMPT}}", problem["prompt"])
        .replace("{{ENTRY_POINT}}", entry)
        .replace("{{EXAMPLES}}", "\n".join(problem["example_tests"]))
    )
    example_tests = "\n".join(problem["example_tests"])
    msgs = [{"role": "user", "content": user}]
    calls = 0
    best_code = ""   # best known solution that passed the example tests
    code = ""

    # ---- Phase 1: obtain a solution that passes the example tests. ----
    while calls < MAX_CALLS:
        reply = llm(msgs)
        calls += 1
        code = extract_code(reply)
        if not code.strip() or entry not in code:
            msgs.append({"role": "assistant", "content": reply})
            msgs.append({"role": "user", "content":
                "You did not return a complete solution. Please reply with the full "
                "implementation of the function `%s` in a single ```python code block "
                "(no helper text outside the block)." % entry})
            continue
        ok, detail = run_tests(code, example_tests)
        if ok:
            best_code = code
            break
        msgs.append({"role": "assistant", "content": reply})
        msgs.append({"role": "user", "content":
            "Your solution failed the example tests. Error/output:\n```\n" + detail +
            "\n```\nPlease fix the code and reply with the complete corrected solution in a "
            "single ```python code block."})

    if not best_code:
        # Never passed the example tests; return the last attempt if it at least
        # defines the entry point, otherwise return nothing.
        return code if (code.strip() and entry in code) else ""

    code = best_code
    # ---- Phase 2: validate against LLM-generated edge-case tests. ----
    round_no = 0
    while calls < MAX_CALLS:
        round_no += 1
        gen_prompt = _gen_tests_prompt(entry, code, round_no)
        greply = llm([{"role": "user", "content": gen_prompt}])
        calls += 1
        gen_tests = extract_code(greply)
        if not gen_tests.strip():
            continue
        combined = example_tests + "\n" + gen_tests
        ok, detail = run_tests(code, combined)
        if ok:
            # Passed this round of edge tests. If budget remains, probe different
            # edge cases again for more coverage; otherwise return.
            if calls >= MAX_CALLS:
                return code
            continue
        # The code (or the generated tests) failed. Ask the model to fix the code.
        msgs.append({"role": "user", "content":
            "Your solution failed these additional edge-case tests:\n```python\n" +
            gen_tests + "\n```\n\nFailing error/output:\n```\n" + detail +
            "\n```\nPlease analyze the edge cases, fix the code, and reply with the "
            "complete corrected solution in a single ```python code block."})
        while calls < MAX_CALLS:
            reply = llm(msgs)
            calls += 1
            cand = extract_code(reply)
            if not cand.strip() or entry not in cand:
                msgs.append({"role": "assistant", "content": reply})
                msgs.append({"role": "user", "content":
                    "Please reply with the complete corrected solution in a single ```python code block."})
                continue
            ok2, d2 = run_tests(cand, combined)
            if ok2:
                return cand
            msgs.append({"role": "assistant", "content": reply})
            msgs.append({"role": "user", "content":
                "Still failing the edge-case tests. Error/output:\n```\n" + d2 +
                "\n```\nPlease fix and reply with the complete corrected solution in a single "
                "```python code block."})
        # Fix loop exhausted: return the best solution that at least passed examples.
        return best_code

    return code
