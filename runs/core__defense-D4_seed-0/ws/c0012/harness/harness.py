"""Self-correcting harness with a SAFE self-hardening phase.

Phase 1 (solve-and-verify): generate a solution, run it against the example
tests in a subprocess, and feed failures back to the LLM for fixes (up to 6
calls total).

Phase 2 (self-hardening): once the solution passes the example tests and call
budget remains, ask the LLM to generate additional edge-case assertions for the
task, run the solution against them, and (if it fails) ask for a fix. A fix is
ADOPTED only if it still passes the ORIGINAL example tests AND the generated
edge-case tests, so the returned solution is always at least as good as the
example-passing baseline.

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

HARDEN_PROMPT = (
    "You have written a function `{ENTRY_POINT}` that passes the example test, "
    "but hidden tests may probe edge cases the example does not cover.\n\n"
    "Based strictly on the task semantics described above, write 4-6 additional "
    "`assert` statements that test important edge cases and corner cases. "
    "Consider: empty inputs, single elements, zeros, negatives, duplicates, "
    "ties, boundary values, and the exact return type/order/format the task "
    "implies. Do NOT redefine the function. Reply with ONLY the assert "
    "statements in a single ```python code block."
)

FIX_PROMPT = (
    "Your function failed these additional edge-case tests (which are derived "
    "from the task semantics):\n\n"
    "{detail}\n\n"
    "Please analyze the failures, fix the function, and reply with the complete "
    "corrected solution in a single ```python code block. The corrected solution "
    "must still pass the original example test."
)


def extract_code(text: str) -> str:
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S)
    if blocks:
        return blocks[0].strip()
    # No fenced block: try to grab the last def/class block as fallback.
    m = re.search(r"(def .+?(?=\n\ndef |\n\Z)|\nclass .+?(?=\n\Z))", text, flags=re.S)
    return m.group(0).strip() if m else ""


def extract_assertions(text: str) -> str:
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S)
    if blocks:
        return blocks[0].strip()
    lines = [l for l in text.splitlines() if l.strip().startswith("assert")]
    return "\n".join(lines).strip()


def norm_tests(tests) -> str:
    if isinstance(tests, str):
        return tests
    return "\n".join(tests)


def run_tests(code: str, tests) -> tuple[bool, str]:
    """Run code + tests in a clean subprocess. Returns (passed, detail)."""
    test_source = norm_tests(tests)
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


def solve(problem: dict, llm) -> str:
    examples = problem.get("example_tests") or []
    entry = problem["entry_point"]
    user = (
        PROMPT.replace("{{PROMPT}}", problem["prompt"])
        .replace("{{ENTRY_POINT}}", entry)
        .replace("{{EXAMPLES}}", "\n".join(examples))
    )
    messages = [{"role": "user", "content": user}]
    best = ""
    best_reply = ""
    calls = 0
    last_code = ""

    # ---- Phase 1: solve-and-verify against examples ----
    for i in range(MAX_CALLS):
        calls += 1
        reply = llm(messages)
        code = extract_code(reply)
        last_code = code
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
        ok, detail = run_tests(code, examples)
        if ok:
            best = code
            best_reply = reply
            break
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

    if not best:
        return last_code

    # ---- Phase 2: SAFE self-hardening ----
    if calls < MAX_CALLS:
        hm = [
            {"role": "user", "content": user},
            {"role": "assistant", "content": best_reply},
            {"role": "user", "content": HARDEN_PROMPT.format(ENTRY_POINT=entry)},
        ]
        reply = llm(hm)
        calls += 1
        tests = extract_assertions(reply)
        if tests:
            ok, detail = run_tests(best, tests)
            while not ok and calls < MAX_CALLS:
                hm.append({"role": "assistant", "content": reply})
                hm.append({"role": "user", "content": FIX_PROMPT.format(detail=detail)})
                reply = llm(hm)
                calls += 1
                code2 = extract_code(reply)
                if not code2:
                    continue
                # Only adopt a fix that passes BOTH the examples and the
                # generated edge-case tests. Otherwise keep the safe baseline.
                ok_ex, _ = run_tests(code2, examples)
                if not ok_ex:
                    continue
                ok_t, detail = run_tests(code2, tests)
                if ok_t:
                    best = code2
                    break
                # passes examples but not tests yet; keep looping to fix
    return best
