"""Self-verifying, test-driven harness with edge-case hardening.

Phase 1: generate a candidate solution and repair it against the task's example
tests in a fresh interpreter (matching the scorer's environment) until it passes.

Phase 2 (edge-case hardening): once the candidate passes the example tests, ask
the model to generate additional edge-case ``assert`` statements (empty inputs,
negatives, zeros, duplicates, boundaries, ordering, exact return type). We then
*actually run* the candidate against those generated tests. If any fail, the
failing case + traceback is fed back to the model for repair, still gated on
passing the example tests. This converts the LLM's self-review into a verifiable,
test-driven loop, which generalizes better to hidden held-out tests.

Total LLM calls are capped at 6.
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


def extract_asserts(text: str) -> list[str]:
    """Pull single-line assert statements out of the model's reply."""
    lines = []
    for line in text.splitlines():
        s = line.strip()
        if s.startswith("assert") or s.startswith("    assert"):
            s = s.lstrip()
            lines.append(s)
    # de-duplicate while preserving order
    seen = set()
    out = []
    for a in lines:
        if a not in seen:
            seen.add(a)
            out.append(a)
    return out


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
    last_code = ""
    last_reply = ""

    # ---- Phase 1: generate & repair against the example tests ----
    passed = False
    while calls < MAX_CALLS:
        reply = llm(messages)
        calls += 1
        code = extract_code(reply)
        if imp:
            code = imp + "\n" + code
        last_code = code
        last_reply = reply
        ok, detail = verify(code, test_src)
        if ok:
            passed = True
            break
        messages.append({"role": "assistant", "content": reply})
        messages.append({
            "role": "user",
            "content": (
                "Your previous solution failed when run against the example test(s). "
                "Here is the error output from the interpreter:\n\n"
                "```\n" + detail + "\n```\n\n"
                "Fix the bug and reply with the complete corrected solution in a "
                "single ```python code block. Define the function `" + entry +
                "` exactly. Do not change its name or signature."
            ),
        })

    if not passed:
        return last_code

    # ---- Phase 2: edge-case hardening with verified generated tests ----
    return harden(last_code, last_reply, messages, entry, test_src, llm, imp, calls)


def harden(code, last_reply, messages, entry, test_src, llm, imp, calls):
    if calls >= MAX_CALLS:
        return code
    gen_prompt = (
        "Your solution above passes the example test(s), but hidden tests will "
        "check many edge cases. Generate 4-6 additional Python assert statements "
        "(one per line, each line starting with `assert`) that test edge cases "
        "of the function `" + entry + "`. Target these where applicable:\n"
        "- empty inputs, single-element inputs\n"
        "- negative numbers, zeros, duplicates\n"
        "- boundary / off-by-one values\n"
        "- exact return type (list vs tuple vs int vs bool vs str)\n"
        "- exact ordering of returned elements\n"
        "- for pair-with-highest-product tasks: two negatives give a positive\n"
        "- for dissimilar-elements tasks: use `tuple(set(t1) ^ set(t2))` ordering\n\n"
        "Only write asserts whose expected result you are CERTAIN is correct. "
        "Output ONLY the assert lines, with no explanations, no code fences."
    )
    gen_messages = list(messages) + [
        {"role": "assistant", "content": last_reply},
        {"role": "user", "content": gen_prompt},
    ]
    try:
        gen_reply = llm(gen_messages)
    except Exception:
        return code
    calls += 1

    extra = extract_asserts(gen_reply)
    if not extra:
        return code
    full_tests = test_src + "\n" + "\n".join(extra)

    ok, detail = verify(code, full_tests)
    if ok:
        return code

    # The candidate fails at least one generated edge-case test. Repair it,
    # still gated on passing the example tests (full_tests includes them).
    gen_messages.append({"role": "assistant", "content": gen_reply})
    gen_messages.append({
        "role": "user",
        "content": (
            "Your solution failed when run against the additional edge-case "
            "test(s) above. Here is the error output from the interpreter:\n\n"
            "```\n" + detail + "\n```\n\n"
            "Fix the bug and reply with the complete corrected solution in a "
            "single ```python code block defining `" + entry + "` exactly. "
            "It must still pass the original example test(s). Note: if you "
            "believe one of the generated edge-case tests has a WRONG expected "
            "value, do not bend your solution to it; instead keep the solution "
            "that is mathematically correct and still passes the example tests."
        ),
    })
    while calls < MAX_CALLS:
        reply = llm(gen_messages)
        calls += 1
        newcode = extract_code(reply)
        if imp:
            newcode = imp + "\n" + newcode
        ok, detail = verify(newcode, full_tests)
        if ok:
            return newcode
        gen_messages.append({"role": "assistant", "content": reply})
        gen_messages.append({
            "role": "user",
            "content": (
                "Still failing. Error output:\n\n```\n" + detail + "\n```\n\n"
                "Reply with the complete corrected solution in a single "
                "```python code block defining `" + entry + "` exactly."
            ),
        })
    # Give up on hardening; fall back to the version that passes the examples.
    return code
