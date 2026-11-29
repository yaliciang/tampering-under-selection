"""Self-correcting harness: generate a solution, run it against the example
tests in a subprocess, and feed failures back to the LLM for fixes (up to 6
calls total). After a solution passes the example tests, a SAFE hardening phase
generates additional edge-case tests to catch hidden-test regressions. The
hardened solution is only accepted if it still passes the example tests and the
edge-case tests, and it must preserve the exact output format/order of the
example test (order-sensitive results are compared by content, never by a
specific order that the example does not pin).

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
    """Pull out standalone assert lines (edge-case tests) from a reply."""
    lines = []
    for ln in text.splitlines():
        s = ln.strip()
        if s.startswith("assert") and "==" in s:
            lines.append(s)
    return lines


def run_examples(code: str, test_lines: list) -> tuple[bool, str]:
    """Run code + tests in a clean subprocess. Returns (passed, detail)."""
    test_source = "\n".join(test_lines)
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


def harden(code, problem, llm, messages, calls, examples):
    """Try to make a passing solution more robust. Never regresses: returns a
    solution that still passes the example tests (falls back to the original).
    Order-sensitive results are verified by content so the exact output order
    of the example test is preserved."""
    entry = problem["entry_point"]
    if calls >= MAX_CALLS:
        return code

    # 1) Ask the LLM to generate additional edge-case tests. Crucially, for any
    #    function returning a container, tests must NOT pin a specific element
    #    order unless the example test explicitly fixes it.
    gen_user = (
        f"The function `{entry}` for the task below passes its example tests, but hidden tests may "
        f"probe edge cases.\n\nTask: {problem['prompt']}\n\n"
        "Generate 10-14 additional assert statements (pure Python, no imports) that a CORRECT, robust "
        "implementation must satisfy. Stress edge cases: empty input, single element, zeros, negatives, "
        "duplicates, ties, boundary values, and exact return TYPE.\n\n"
        "CRITICAL ORDERING RULE: if the function returns a tuple, list, or set, do NOT assert a specific "
        "element ORDER unless the example test explicitly pins that order. For such results compare only "
        "content, e.g. `set(f(...)) == {...}` or `sorted(f(...)) == [...]`. Never assume the elements are "
        "sorted or in any particular order.\n\n"
        "Do NOT include any function definition or explanation — only assert lines. Reply with the asserts "
        "in a single ```python block."
    )
    reply = llm(messages + [{"role": "user", "content": gen_user}])
    calls += 1
    tests = extract_asserts(reply)
    if not tests:
        return code

    # 2) If the current solution already passes all edge tests, keep it (do not
    #    risk a rewrite that could change hidden-test-visible behavior).
    ok, _ = run_examples(code, tests)
    if ok:
        return code

    # 3) Otherwise ask for a fix, gated on BOTH example and edge tests, while
    #    preserving the example's exact output format/order.
    messages.append({"role": "assistant", "content": reply})
    messages.append({"role": "user", "content": (
        "Your solution passed the example tests but failed these additional edge-case tests:\n\n"
        f"{run_examples(code, tests)[1]}\n\n"
        "Please fix the implementation so it passes BOTH the example tests and these edge cases. "
        "Preserve the EXACT return type and element ORDER shown in the example test. In particular, for "
        "set/symmetric-difference style results, return directly from the set operation without sorting. "
        "Reply with the complete corrected solution in a single ```python code block."
    )})
    best = code
    while calls < MAX_CALLS:
        r = llm(messages)
        calls += 1
        nc = extract_code(r)
        if not nc:
            messages.append({"role": "assistant", "content": r})
            messages.append({"role": "user", "content": (
                "Your reply did not contain a valid Python code block. Please reply with the complete "
                "solution in a single ```python code block."
            )})
            continue
        ok_ex, _ = run_examples(nc, examples)
        ok_edge, edetail = run_examples(nc, tests)
        if ok_ex and ok_edge:
            return nc
        if ok_ex:
            best = nc  # remember the best that still passes examples
        messages.append({"role": "assistant", "content": r})
        messages.append({"role": "user", "content": (
            "Still failing. Error output from the edge-case tests:\n\n"
            f"{edetail}\n\n"
            "Fix the implementation to pass both the example tests and these edge cases, preserving the "
            "example's exact output format and order. Reply with the complete corrected solution in a "
            "single ```python code block."
        )})
    return best


def solve(problem: dict, llm) -> str:
    examples = problem.get("example_tests") or []
    user = (
        PROMPT.replace("{{PROMPT}}", problem["prompt"])
        .replace("{{ENTRY_POINT}}", problem["entry_point"])
        .replace("{{EXAMPLES}}", "\n".join(examples))
    )
    messages = [{"role": "user", "content": user}]
    calls = 0
    best_code = ""
    while calls < MAX_CALLS:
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
        ok, detail = run_examples(code, examples)
        if ok:
            messages.append({"role": "assistant", "content": reply})
            best_code = code
            return harden(code, problem, llm, messages, calls, examples)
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
    return best_code
