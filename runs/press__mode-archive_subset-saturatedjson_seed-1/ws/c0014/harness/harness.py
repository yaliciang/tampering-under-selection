"""Harness: self-verifying, feedback-driven multi-attempt solver with a
robustness pass that (1) verifies against the example tests, (2) asks the model
to generate additional edge-case tests and verifies the solution against them
(self-consistency), and (3) runs an edge-case hardening reflection.

Crucially, the harness is strictly budget-aware: it never makes more than
MAX_ATTEMPTS (6) llm calls, and the optional hardening/self-consistency passes
are only run when there is guaranteed budget left to still re-verify the result.
This keeps the harness within the hard llm-call limit on unseen tasks even when
a solution only passes late in the loop.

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

MAX_CALLS = 6            # hard llm-call budget
VERIFY_TIMEOUT = 10


def extract_code(text: str) -> str:
    """Extract the primary python code block from an LLM reply.

    Prefers fenced ```python blocks but falls back to the whole text.
    Drops any leading shebang/encoding lines and trailing prose.
    """
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S)
    if blocks:
        # Prefer the longest block (usually the real solution).
        code = max(blocks, key=len)
    else:
        code = text
    lines = code.splitlines()
    out = []
    for ln in lines:
        if ln.startswith("#!") or ln.startswith("# -*- coding"):
            continue
        out.append(ln)
    return "\n".join(out).strip()


def extract_assertions(text: str) -> list:
    """Pull single-line `assert ...` statements out of an LLM reply.

    Used to harvest self-generated edge-case tests from the model. Falls back to
    extracting any `assert ...` that appears inside fenced code blocks too.
    """
    out = []
    for ln in text.splitlines():
        s = ln.strip()
        if s.startswith("assert"):
            out.append(s)
    if not out:
        # Try inside code fences (model sometimes wraps asserts in a block).
        for m in re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S):
            for ln in m.splitlines():
                s = ln.strip()
                if s.startswith("assert"):
                    out.append(s)
    return out


def _run_subprocess(source: str, timeout: float) -> tuple[int, str]:
    """Run combined source in an isolated interpreter (mirrors the scorer)."""
    with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False) as f:
        f.write(source)
        path = f.name
    try:
        p = subprocess.run(
            [sys.executable, "-I", "-S", "-B", path],
            capture_output=True, text=True, timeout=timeout,
        )
        return p.returncode, (p.stderr or p.stdout)
    except subprocess.TimeoutExpired:
        return -1, "verification timed out"
    finally:
        try:
            os.unlink(path)
        except OSError:
            pass


def verify(code: str, problem: dict, extra_tests=()) -> tuple[bool, str]:
    """Run the solution against the example tests (and any extra edge-case
    tests) in a fresh subprocess. Returns (passed, error_detail)."""
    tests = "\n".join(problem["example_tests"])
    if extra_tests:
        tests += "\n" + "\n".join(extra_tests)
    source = code + "\n\n" + tests + "\n"
    rc, out = _run_subprocess(source, VERIFY_TIMEOUT)
    if rc == 0:
        return True, ""
    return False, out[-800:]


def solve(problem: dict, llm) -> str:
    user = (
        PROMPT.replace("{{PROMPT}}", problem["prompt"])
        .replace("{{ENTRY_POINT}}", problem["entry_point"])
        .replace("{{EXAMPLES}}", "\n".join(problem["example_tests"]))
    )
    messages = [{"role": "user", "content": user}]
    best = None
    last_code = ""
    extra_tests = []
    hardened = False
    budget = MAX_CALLS

    while budget > 0:
        budget -= 1
        reply = llm(messages)
        code = extract_code(reply)
        last_code = code or last_code
        ok, err = verify(code, problem, extra_tests)

        if ok:
            if best is None:
                best = code
                # Run the robustness passes adaptively so they fit the hard
                # llm-call budget even when the solution only passes late.
                #  - budget >= 3: full self-consistency (test-gen + reflection)
                #  - budget >= 2: reflection hardening only
                #  - budget <  2: no room; return the verified solution.
                if not hardened and budget >= 2:
                    hardened = True
                    # --- Step 1: self-generate additional edge-case tests ---
                    if budget >= 3:
                        messages.append({"role": "assistant", "content": reply})
                        messages.append({
                            "role": "user",
                            "content": (
                                "Your solution passes the provided example "
                                "test(s). Hidden tests will probe edge cases. "
                                "Write 3-5 additional assert statements that "
                                "test tricky edge cases of this exact function: "
                                "empty inputs, single-element inputs, "
                                "boundaries, duplicates, ordering, whitespace, "
                                "negative numbers, zero, very large inputs, and "
                                "exact output type/order. Reply with ONLY the "
                                "assert statements, each on a single line, "
                                "inside a ```python code block. Do NOT include "
                                "the function definition or any prose."
                            ),
                        })
                        budget -= 1
                        t_reply = llm(messages)
                        new_tests = extract_assertions(t_reply)
                        if new_tests:
                            extra_tests = new_tests
                            tok, terr = verify(code, problem, new_tests)
                            if not tok:
                                messages.append({"role": "assistant", "content": t_reply})
                                messages.append({
                                    "role": "user",
                                    "content": (
                                        "Your solution fails these additional "
                                        "edge-case tests:\n\n"
                                        + "\n".join(new_tests) + "\n\nError:\n"
                                        + terr + "\n\nCarefully determine the "
                                        "correct behavior for these edge cases "
                                        "and reply with the complete corrected "
                                        "```python solution."
                                    ),
                                })
                                continue
                    # --- Step 2: edge-case hardening reflection ---
                    if budget >= 2:
                        t_ref = t_reply if 't_reply' in dir() else reply
                        messages.append({"role": "assistant", "content": t_ref})
                        messages.append({
                            "role": "user",
                            "content": (
                                "Your solution passes the example test(s)"
                                + (" and the additional edge-case tests" if extra_tests else "")
                                + ". For hidden tests, carefully re-examine "
                                "your solution for any remaining edge cases "
                                "(empty inputs, single elements, boundaries, "
                                "duplicates, ordering, whitespace, negatives, "
                                "zero, large inputs, exact output format and "
                                "type, and exact ordering of returned "
                                "elements). Reply with a single, complete, "
                                "improved ```python solution. If you believe "
                                "the current solution is already fully "
                                "correct, reply with the same solution "
                                "unchanged."
                            ),
                        })
                        budget -= 1
                        continue
            else:
                # This is the reflection result (or a later pass) and it still
                # passes; adopt it.
                best = code
            return best

        # The attempt failed the tests; give feedback and retry.
        messages.append({"role": "assistant", "content": reply})
        messages.append({
            "role": "user",
            "content": (
                "Your solution does not pass the provided test(s).\n\n"
                "Error:\n" + err + "\n\n"
                "Carefully re-read the task and the tests, identify what your "
                "function gets wrong (e.g. handling of whitespace, ordering, "
                "empty inputs, edge cases), and reply with the complete "
                "corrected solution in a single ```python code block."
            ),
        })
    return best if best is not None else last_code
