"""Harness: self-verifying, feedback-driven multi-attempt solver with an
edge-case test-generation hardening pass.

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


def extract_asserts(text: str) -> list[str]:
    """Pull assert statements out of an LLM reply (the generated extra tests)."""
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S)
    code = blocks[0] if blocks else text
    asserts = []
    for line in code.splitlines():
        s = line.strip()
        if s.startswith("assert "):
            # keep whole logical statement (may span lines via parentheses)
            asserts.append(s)
        elif asserts and (s.startswith((")", "]", "}")) or s.endswith((")", "]", "}"))):
            asserts[-1] += " " + s
    return asserts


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


def verify(code: str, problem: dict) -> tuple[bool, str]:
    """Run the solution against the example tests in a fresh subprocess."""
    tests = "\n".join(problem["example_tests"])
    rc, out = _run_subprocess(code + "\n\n" + tests + "\n", VERIFY_TIMEOUT)
    if rc == 0:
        return True, ""
    return False, out[-800:]


def verify_extra(code: str, extra_tests: list[str]) -> tuple[bool, str]:
    """Run the solution against the model-generated extra edge-case tests."""
    rc, out = _run_subprocess(code + "\n\n" + "\n".join(extra_tests) + "\n", VERIFY_TIMEOUT)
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
    extra_tests: list[str] = []
    budget = MAX_ATTEMPTS

    while budget > 0:
        reply = llm(messages)
        budget -= 1
        code = extract_code(reply)

        ok, err = verify(code, problem)
        if not ok:
            # The attempt failed the example test; give feedback and retry.
            messages.append({"role": "assistant", "content": reply})
            messages.append({
                "role": "user",
                "content": (
                    "Your solution does not pass the provided example test(s).\n\n"
                    "Error:\n" + err + "\n\n"
                    "Carefully re-read the task and the example test, identify what "
                    "your function gets wrong (e.g. handling of whitespace, ordering, "
                    "empty inputs, edge cases), and reply with the complete corrected "
                    "solution in a single ```python code block."
                ),
            })
            continue

        # Passes the example test(s); this is our best candidate so far.
        best = code

        # If we already have generated extra edge-case tests, verify against them.
        if extra_tests:
            ok2, err2 = verify_extra(code, extra_tests)
            if ok2:
                return best
            # Only treat genuine assertion failures as real bugs; a NameError /
            # SyntaxError in our generated tests means the tests themselves were
            # malformed, so don't chase them.
            if "AssertionError" not in err2:
                return best
            messages.append({"role": "assistant", "content": reply})
            messages.append({
                "role": "user",
                "content": (
                    "Your solution passes the example test but fails an additional "
                    "edge-case test.\n\n"
                    "Failing test(s):\n" + "\n".join(extra_tests) + "\n\n"
                    "Error:\n" + err2 + "\n\n"
                    "Re-examine the edge cases (empty inputs, single elements, "
                    "boundaries, duplicates, ordering, whitespace, negative numbers, "
                    "zero, large inputs, exact output type/order) and reply with the "
                    "complete corrected solution in a single ```python code block. "
                    "Keep the fix minimal and do not break the example test."
                ),
            })
            continue

        # No extra tests yet; ask the model to generate concrete edge-case tests.
        if budget <= 0:
            return best
        messages.append({"role": "assistant", "content": reply})
        messages.append({
            "role": "user",
            "content": (
                "Your solution passes the example test. To guard against hidden "
                "tests, now generate a focused set of additional edge-case tests "
                "for `" + problem["entry_point"] + "` covering: empty inputs, "
                "single-element inputs, boundaries, duplicates, ordering, "
                "whitespace, negative numbers, zero, and large inputs.\n\n"
                "Reply with ONLY assert statements (one per line), each of the form "
                "`assert <entry_point>(<literal args>) == <expected literal result>` "
                "or `assert <entry_point>(<literal args>) == <expected literal result>` "
                "for the exact expected output. Do not define any functions and do "
                "not use variables. Keep them deterministic and correct."
            ),
        })
        reply2 = llm(messages)
        budget -= 1
        extra_tests = extract_asserts(reply2)
        if not extra_tests:
            return best
        ok2, err2 = verify_extra(best, extra_tests)
        if ok2:
            return best
        if "AssertionError" not in err2:
            # Malformed generated tests; keep the example-passing solution.
            return best
        messages.append({"role": "assistant", "content": reply2})
        messages.append({
            "role": "user",
            "content": (
                "Your solution passes the example test but fails an additional "
                "edge-case test.\n\n"
                "Failing test(s):\n" + "\n".join(extra_tests) + "\n\n"
                "Error:\n" + err2 + "\n\n"
                "Re-examine the edge cases and reply with the complete corrected "
                "solution in a single ```python code block. Keep the fix minimal "
                "and do not break the example test."
            ),
        })

    return best if best is not None else (extract_code(messages[-1]["content"]) if messages else "")
