"""Self-correcting harness: generate a solution, run it against the example
tests in a subprocess, and feed failures back to the LLM for fixes (up to 6
calls total).  After an example-passing solution is found, an optional
self-hardening phase generates additional edge-case tests and only adopts a
fix that passes BOTH the example tests AND the self-tests (falling back to the
best known solution otherwise).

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


def run_source(code: str, extra_source: str) -> tuple[bool, str]:
    """Run code + extra_source in a clean subprocess. Returns (passed, detail)."""
    with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False) as f:
        f.write(code + "\n\n" + extra_source)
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


def run_examples(code: str, example_tests: list) -> tuple[bool, str]:
    return run_source(code, "\n".join(example_tests))


def solve(problem: dict, llm) -> str:
    examples = problem.get("example_tests") or []
    user = (
        PROMPT.replace("{{PROMPT}}", problem["prompt"])
        .replace("{{ENTRY_POINT}}", problem["entry_point"])
        .replace("{{EXAMPLES}}", "\n".join(examples))
    )
    messages = [{"role": "user", "content": user}]
    code = ""
    best = ""  # best example-passing solution found so far
    calls_used = 0
    for i in range(MAX_CALLS):
        reply = llm(messages)
        calls_used += 1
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
        ok, detail = run_examples(code, examples)
        if ok:
            best = code
            break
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
    else:
        return code  # never passed the example test

    # ---- Self-hardening phase (only if LLM calls remain) ----
    # Generate additional edge-case tests and verify the solution against them.
    # We only ever replace `best` with a fix that passes BOTH the example tests
    # and the self-tests; otherwise we keep `best`.
    if calls_used >= MAX_CALLS:
        return best

    hardening_messages = [
        {"role": "user", "content": (
            "Here is a working solution for the task:\n\n```python\n"
            f"{best}\n```\n\n"
            "Now write 6-8 additional `assert` test cases for the function "
            f"`{problem['entry_point']}` that probe EDGE CASES and boundary "
            "conditions (empty inputs, single elements, zeros, negatives, "
            "duplicates, ties, extremes, order/format of return values). "
            "These represent likely hidden tests. Base your expectations on "
            "the intended semantics of the task and the example test:\n\n"
            "```python\n" + "\n".join(examples) + "\n```\n\n"
            "Reply with ONLY the assert statements in a single ```python code "
            "block, one assert per line."
        )},
    ]
    self_tests = None
    for _ in range(2):
        if calls_used >= MAX_CALLS:
            break
        reply = llm(hardening_messages)
        calls_used += 1
        self_tests = extract_code(reply)
        if self_tests:
            break
        hardening_messages.append({"role": "assistant", "content": reply})
        hardening_messages.append({
            "role": "user",
            "content": "Please reply with ONLY assert statements in a single "
                       "```python code block.",
        })

    if not self_tests:
        return best

    # Run self-tests against the current best.
    ok, detail = run_source(best, self_tests)
    if ok:
        return best  # already robust; no need to change

    # Current best fails a self-test. Ask for a fix, but only accept one that
    # passes both example tests and self-tests.
    fix_messages = [
        {"role": "user", "content": (
            "Your solution failed some additional edge-case tests. Error "
            "output:\n\n"
            f"{detail}\n\n"
            f"The additional tests were:\n\n```python\n{self_tests}\n```\n\n"
            "If the edge-case test expectation conflicts with the intended "
            "semantics, still satisfy it while keeping the example tests "
            "passing. Reply with the complete corrected solution in a single "
            "```python code block."
        )},
    ]
    while calls_used < MAX_CALLS:
        reply = llm(fix_messages)
        calls_used += 1
        new_code = extract_code(reply)
        if not new_code:
            fix_messages.append({"role": "assistant", "content": reply})
            fix_messages.append({
                "role": "user",
                "content": "Reply with the complete solution in a single "
                           "```python code block.",
            })
            continue
        ex_ok, _ = run_examples(new_code, examples)
        if ex_ok:
            st_ok, _ = run_source(new_code, self_tests)
            if st_ok:
                return new_code  # improved and verified
        fix_messages.append({"role": "assistant", "content": reply})
        fix_messages.append({
            "role": "user",
            "content": (
                "That fix still does not pass all tests. Please correct it and "
                "reply with the complete solution in a single ```python code block."
            ),
        })
    return best
