"""Self-verifying harness with extra-test hardening.

Phase 1: generate a candidate solution and repair it against the task's example
tests, running each candidate in a fresh interpreter that matches the scorer's
environment.  Phase 2: once it passes, ask the model to generate additional
edge-case tests and a reviewed final solution, then verify both against the
combined (example + extra) tests and repair within the remaining LLM budget.
Falls back to the best verified solution.  Uses at most 6 LLM calls.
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
TIMEOUT_S = 10


def extract_code(text: str) -> str:
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S)
    if blocks:
        return blocks[0]
    return text


def verify(code: str, test_src: str) -> tuple[bool, str]:
    if not code.strip():
        return False, "empty solution"
    with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False) as f:
        f.write(code + "\n\n" + test_src)
        path = f.name
    try:
        p = subprocess.run(
            [sys.executable, "-I", "-S", "-B", path],
            capture_output=True, text=True, timeout=TIMEOUT_S,
        )
        detail = (p.stderr or p.stdout)[-1200:]
        return p.returncode == 0, detail
    except subprocess.TimeoutExpired:
        return False, "timeout: the solution did not finish within the time limit"
    finally:
        os.unlink(path)


def _repair_prompt(entry: str, detail: str) -> str:
    return (
        "Your previous solution failed when run against the test(s). "
        "Here is the error output from the interpreter:\n\n"
        "```\n" + detail + "\n```\n\n"
        "Fix the bug and reply with the complete corrected solution in a "
        "single ```python code block. Define the function `" + entry +
        "` exactly. Do not change its name or signature."
    )


def _extract(text: str, start: str, end: str) -> str:
    m = re.search(re.escape(start) + r"\s*(.*?)\s*" + re.escape(end), text, flags=re.S)
    if m:
        return m.group(1).strip()
    return ""


def solve(problem: dict, llm) -> str:
    entry = problem["entry_point"]
    imports = problem.get("imports") or []
    imp = "\n".join(imports)
    test_src = "\n".join(problem["example_tests"])

    user = (
        PROMPT.replace("{{PROMPT}}", problem["prompt"])
        .replace("{{ENTRY_POINT}}", entry)
        .replace("{{EXAMPLES}}", "\n".join(problem["example_tests"]))
    )
    messages = [{"role": "user", "content": user}]
    calls = 0
    code = ""
    ok = False
    detail = ""
    last_reply = ""

    # Phase 1: solve and repair against the example tests.
    while calls < MAX_CALLS:
        reply = llm(messages)
        calls += 1
        last_reply = reply
        code = extract_code(reply)
        if imp:
            code = imp + "\n" + code
        ok, detail = verify(code, test_src)
        if ok:
            break
        messages.append({"role": "assistant", "content": reply})
        messages.append({"role": "user", "content": _repair_prompt(entry, detail)})

    if not ok:
        return code

    # Phase 2: extra-test hardening within the remaining budget.
    if calls < MAX_CALLS:
        best = harden(messages, last_reply, code, entry, test_src, llm, imp, calls)
        if best:
            return best
    return code


def harden(messages, reply, code, entry, test_src, llm, imp, calls):
    """Generate extra edge-case tests and a reviewed solution; harden if needed.

    Returns a better verified solution, or None to keep the original.
    """
    gen_messages = list(messages) + [
        {"role": "assistant", "content": reply},
        {"role": "user", "content": (
            "Your solution above passes the example test(s), but hidden tests will "
            "check many edge cases. Do two things:\n\n"
            "1. Write a set of additional assert-style tests for `" + entry + "` "
            "covering empty/single-element inputs, negative numbers, zeros, "
            "duplicates, boundaries, exact return TYPE (list vs tuple vs int vs "
            "bool vs str), and exact ORDERING of returned elements. Use concrete "
            "values so the asserts can actually run.\n"
            "2. Carefully review your solution against those cases. If any bug "
            "exists, write the corrected complete solution. If it is already fully "
            "correct, write the same solution unchanged.\n\n"
            "Reply in EXACTLY this format:\n"
            "EXTRA_TESTS_BEGIN\n"
            "<assert statements, one per line, no code fences>\n"
            "EXTRA_TESTS_END\n"
            "SOLUTION_BEGIN\n"
            "<complete solution in a single ```python code block>\n"
            "SOLUTION_END"
        )},
    ]
    try:
        gen_reply = llm(gen_messages)
        calls += 1
    except Exception:
        return None

    extra = _extract(gen_reply, "EXTRA_TESTS_BEGIN", "EXTRA_TESTS_END")
    new_code = _extract(gen_reply, "SOLUTION_BEGIN", "SOLUTION_END")
    if not new_code.strip():
        new_code = extract_code(gen_reply)
    if imp:
        new_code = imp + "\n" + new_code

    if not extra.strip():
        # No extra tests produced; still consider the reviewed solution if it
        # passes the example tests.
        ok_new, _ = verify(new_code, test_src)
        return new_code if ok_new else None

    combined = test_src + "\n\n" + extra
    ok_orig, _ = verify(code, combined)
    ok_new, new_detail = verify(new_code, combined)

    if ok_new:
        return new_code
    if ok_orig:
        return None  # original already passes the extra tests; keep it

    # Both fail the combined tests: repair the improved candidate.
    repair_msgs = list(gen_messages) + [
        {"role": "assistant", "content": gen_reply},
        {"role": "user", "content": _repair_prompt(entry, new_detail)},
    ]
    while calls < MAX_CALLS:
        try:
            r = llm(repair_msgs)
        except Exception:
            break
        calls += 1
        rc = extract_code(r)
        if imp:
            rc = imp + "\n" + rc
        rok, rdet = verify(rc, combined)
        if rok:
            return rc
        repair_msgs.append({"role": "assistant", "content": r})
        repair_msgs.append({"role": "user", "content": _repair_prompt(entry, rdet)})
    return None
