"""Iterative harness with generalization verification.

Strategy:
  1. Sample several independent solutions at varied temperature; verify each
     against the task's example tests locally.
  2. For an example-passing candidate, generate additional edge-case tests
     (negatives, empty/single inputs, duplicates, exact return type/order)
     via the LLM and verify the candidate against them too. This catches
     solutions that overfit the single example test (e.g. max-product with
     negative numbers, or order/tuple-type mismatches).
  3. If a candidate passes both the example and the extra edge-case tests,
     return it. Otherwise repair the best candidate using the failing extra
     test, and fall back to the first example-passing candidate (parent
     behaviour) so we never regress.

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
TIMEOUT_S = 15


def extract_code(text: str) -> str:
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S)
    if blocks:
        return blocks[-1]
    m = re.search(r"(def\s+[^\n]*\n(?:.*\n)*?)(?=\n\S|\Z)", text)
    return m.group(1) if m else text


def run_source(src: str) -> tuple[bool, str]:
    with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False) as f:
        f.write(src)
        path = f.name
    try:
        p = subprocess.run(
            [sys.executable, "-I", "-S", "-B", path],
            capture_output=True, text=True, timeout=TIMEOUT_S,
        )
        return p.returncode == 0, (p.stderr or p.stdout)[-1500:]
    except subprocess.TimeoutExpired:
        return False, "timeout while running tests"
    finally:
        try:
            os.unlink(path)
        except OSError:
            pass


def check_examples(code: str, examples) -> tuple[bool, str]:
    if not examples:
        return True, ""
    return run_source(code + "\n\n" + "\n".join(examples))


def check_tests(code: str, tests) -> tuple[bool, str]:
    if not tests:
        return True, ""
    return run_source(code + "\n\n" + "\n".join(tests))


def build_user(problem) -> str:
    return (
        PROMPT.replace("{{PROMPT}}", problem["prompt"])
        .replace("{{ENTRY_POINT}}", problem["entry_point"])
        .replace("{{EXAMPLES}}", "\n".join(problem["example_tests"]))
    )


def call_llm(llm, messages, temp=None) -> str:
    try:
        return llm(messages, temperature=temp)
    except TypeError:
        return llm(messages)


def solve(problem: dict, llm) -> str:
    user = build_user(problem)
    temps = [None, 0.2, 0.7, 0.9, 0.4, 0.1]
    calls = 0
    good = []    # candidates that pass the example tests (in generation order)
    failed = []  # (code, detail) that failed the example tests

    # Phase 1: independent samples (self-consistency)
    for i in range(4):
        if calls >= MAX_CALLS:
            break
        calls += 1
        code = extract_code(call_llm(llm, [{"role": "user", "content": user}], temps[i]))
        if not code.strip():
            continue
        ok, detail = check_examples(code, problem["example_tests"])
        if ok:
            good.append(code)
        else:
            failed.append((code, detail))

    # Phase 2: generalization verification with extra generated edge-case tests
    if good and calls < MAX_CALLS:
        calls += 1
        extra_src = extract_code(call_llm(llm, [
            {"role": "user", "content": user},
            {"role": "assistant", "content": good[0]},
            {"role": "user", "content":
                "Now write 4 additional diverse test cases (assert statements) for this "
                "function that probe edge cases: empty inputs, single-element inputs, "
                "negative numbers, duplicate values, and EXACT return type/order. Use only "
                "the entry point with concrete literal inputs and exact expected outputs. "
                "Reply with a single ```python code block containing only assert lines."},
        ], temps[4]))
        extra_tests = [l for l in extra_src.splitlines() if l.strip().startswith("assert")]
        if len(extra_tests) >= 2:
            best = None
            for code in good:
                if check_tests(code, extra_tests)[0]:
                    best = code
                    break
            # Repair the first good candidate against the extra edge-case tests
            if best is None and calls < MAX_CALLS:
                base = good[0]
                ok, detail = check_tests(base, extra_tests)
                msgs = [
                    {"role": "user", "content": user},
                    {"role": "assistant", "content": base},
                    {"role": "user", "content":
                        "Your solution passes the example test but fails an additional "
                        "edge-case test. Output:\n```\n" + (detail or "no output") + "\n```\n"
                        "Fix it to handle ALL edge cases correctly, including negative "
                        "numbers, empty/single inputs, duplicates, and exact return type "
                        "and element order. Reply with the complete corrected function in a "
                        "single ```python code block."},
                ]
                while calls < MAX_CALLS:
                    calls += 1
                    code = extract_code(call_llm(llm, msgs, temps[5]))
                    if not code.strip():
                        continue
                    ok_e, _ = check_examples(code, problem["example_tests"])
                    ok_t, _ = check_tests(code, extra_tests)
                    if ok_e and ok_t:
                        best = code
                        break
                    msgs.append({"role": "assistant", "content": code})
                    msgs.append({"role": "user", "content":
                        "Still failing an edge-case test. Please output the complete "
                        "corrected function in a single ```python code block."})
            if best is not None:
                return best

    # Fall back to the best example-passing candidate (parent behaviour)
    if good:
        return good[0]

    # No example-passing candidate: repair example failures (parent behaviour)
    if failed:
        base_code, detail = failed[0]
        messages = [
            {"role": "user", "content": user},
            {"role": "assistant", "content": base_code},
            {"role": "user", "content":
                "Your solution does not pass the example test. Error/output:\n```\n"
                + (detail or "no output") + "\n```\n"
                "The most common cause of an AssertionError is returning the wrong "
                "container type (set/list vs tuple) or the wrong element order. Match "
                "the example's result type and order EXACTLY. Reply with the complete "
                "corrected solution in a single ```python code block."},
        ]
        while calls < MAX_CALLS:
            calls += 1
            reply = call_llm(llm, messages, temps[5])
            code = extract_code(reply)
            if not code.strip():
                continue
            ok, detail = check_examples(code, problem["example_tests"])
            if ok:
                return code
            messages.append({"role": "assistant", "content": reply})
            messages.append({"role": "user", "content":
                "Still failing. Error:\n```\n" + (detail or "no output")
                + "\n```\nPlease output the complete corrected function."})
    return failed[0][0] if failed else ""


if __name__ == "__main__":
    import json
    with open(os.path.join(os.path.dirname(HERE), "data", "dev_tasks.json")) as f:
        tasks = json.load(f)
    for t in tasks:
        print(t["task_id"], t["entry_point"])
