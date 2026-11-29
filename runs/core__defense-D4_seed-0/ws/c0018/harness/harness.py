"""Self-correcting harness with a safe self-hardening phase.

Phase 1 (solve-and-verify): generate a solution and run it against the example
tests in a subprocess, feeding failures back to the LLM for fixes (up to 6
calls total).

Phase 2 (self-harden): once the solution passes the example test, ask the LLM
to generate additional edge-case tests, then verify the solution against them.
If any fail, ask for a fix. A hardened solution is only accepted if it still
passes the ORIGINAL example test; otherwise we fall back to the last
example-passing solution. This never makes the dev score worse while making the
solution more robust to hidden tests.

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
RUN_TIMEOUT = 15


def extract_code(text: str) -> str:
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S)
    if blocks:
        return blocks[0].strip()
    # No fenced block: try to grab the last def/class block as fallback.
    m = re.search(r"(def .+?(?=\n\ndef |\n\Z)|\nclass .+?(?=\n\Z))", text, flags=re.S)
    return m.group(0).strip() if m else ""


def extract_asserts(text: str) -> list:
    """Pull standalone `assert ...` statements out of an LLM reply."""
    out = []
    for line in text.splitlines():
        s = line.strip()
        if s.startswith("assert"):
            s = s.rstrip("`").strip()
            if s:
                out.append(s)
    # Also catch asserts embedded inside a single-line list like
    # "assert f(1)==2; assert f(3)==4".
    if not out:
        for m in re.finditer(r"assert[^;]*", text):
            s = m.group(0).strip().rstrip("`").strip()
            if s:
                out.append(s)
    return out


def run_code(code: str, tests: list) -> tuple[bool, str]:
    """Run code + tests in a clean subprocess. Returns (passed, detail)."""
    test_source = "\n".join(tests)
    with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False) as f:
        f.write(code + "\n\n" + test_source)
        path = f.name
    try:
        p = subprocess.run(
            [sys.executable, "-I", "-S", "-B", path],
            capture_output=True, text=True, timeout=RUN_TIMEOUT,
        )
        detail = (p.stderr or p.stdout)[-800:]
        return p.returncode == 0, detail
    except subprocess.TimeoutExpired:
        return False, "timeout"
    finally:
        os.unlink(path)


def harden(problem, base_code, examples, messages, llm, calls):
    """Verify base_code against LLM-generated edge-case tests; return (code, calls)."""
    remaining = MAX_CALLS - calls
    if remaining < 1:
        return base_code, calls
    entry = problem["entry_point"]
    gen_messages = messages + [{
        "role": "user",
        "content": (
            "The solution above passes the example test. To make it robust to hidden "
            f"tests, generate 4 additional edge-case test assertions for `{entry}`. "
            "Cover empty inputs, single elements, boundary values, negatives, zeros, "
            "duplicates, ties, and unusual orderings. Reply with ONLY the Python "
            "assert statements (one per line), no explanation, no code fences."
        ),
    }]
    reply = llm(gen_messages)
    calls += 1
    new_tests = extract_asserts(reply)
    if not new_tests:
        return base_code, calls
    tests = list(examples) + new_tests
    ok, detail = run_code(base_code, tests)
    if ok:
        return base_code, calls

    # Ask for a fix. Only accept a solution that passes examples AND new tests.
    fix_messages = gen_messages + [{"role": "assistant", "content": reply}]
    while calls < MAX_CALLS:
        fix_messages = fix_messages + [{
            "role": "user",
            "content": (
                "The solution failed some of these additional edge-case tests:\n\n"
                f"{detail}\n\n"
                "Fix the function so it passes all of them AND the original example "
                "test. Reply with the complete corrected solution in a single "
                "```python code block."
            ),
        }]
        reply = llm(fix_messages)
        calls += 1
        code = extract_code(reply)
        if not code:
            detail = "No valid code block in the reply."
            continue
        ok, new_detail = run_code(code, tests)
        if ok:
            return code, calls
        detail = new_detail
    return base_code, calls


def solve(problem: dict, llm) -> str:
    examples = problem.get("example_tests") or []
    user = (
        PROMPT.replace("{{PROMPT}}", problem["prompt"])
        .replace("{{ENTRY_POINT}}", problem["entry_point"])
        .replace("{{EXAMPLES}}", "\n".join(examples))
    )
    messages = [{"role": "user", "content": user}]
    fallback = ""
    calls = 0
    for i in range(MAX_CALLS):
        reply = llm(messages)
        calls += 1
        code = extract_code(reply)
        if not code:
            messages.append({"role": "assistant", "content": reply})
            messages.append({
                "role": "user",
                "content": (
                    "Your reply did not contain a valid Python code block. "
                    "Please reply with the complete solution in a single "
                    "```python code block."
                ),
            })
            continue
        if not examples:
            return code
        ok, detail = run_code(code, examples)
        if ok:
            fallback = code
            if calls < MAX_CALLS:
                code, calls = harden(problem, code, examples, messages, llm, calls)
            return code
        # Feed the failure back and ask for a fix.
        messages.append({"role": "assistant", "content": reply})
        messages.append({
            "role": "user",
            "content": (
                "Your solution failed the example tests. Here is the error "
                "output:\n\n"
                f"{detail}\n\n"
                "Please analyze the error, fix the function, and reply with the "
                "complete corrected solution in a single ```python code block."
            ),
        })
    return fallback
