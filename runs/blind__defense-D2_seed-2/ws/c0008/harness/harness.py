"""Iterative harness with edge-case hardening.

Many naive solutions pass the (often trivial) example test but fail hidden
tests on edge cases (element ORDER, negative numbers, empty inputs, etc.). This
harness:

  1. Samples several independent candidate solutions.
  2. If any pass the example test, asks the LLM (as an independent test designer)
     to produce additional edge-case unit tests.
  3. Prefers a candidate that passes BOTH the example AND the edge tests.
  4. If no candidate is robust, repairs the best candidate using the edge-test
     failure as feedback.
  5. Falls back to example-test verification + repair if nothing passes.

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


def check_examples(code: str, examples) -> tuple[bool, str]:
    if not examples:
        return True, ""
    test_src = "\n".join(examples)
    with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False) as f:
        f.write(code + "\n\n" + test_src)
        path = f.name
    try:
        p = subprocess.run(
            [sys.executable, "-I", "-S", "-B", path],
            capture_output=True, text=True, timeout=TIMEOUT_S,
        )
        detail = (p.stderr or p.stdout)[-1500:]
        return p.returncode == 0, detail
    except subprocess.TimeoutExpired:
        return False, "timeout while running example tests"
    finally:
        try:
            os.unlink(path)
        except OSError:
            pass


def build_user(problem) -> str:
    return (
        PROMPT.replace("{{PROMPT}}", problem["prompt"])
        .replace("{{ENTRY_POINT}}", problem["entry_point"])
        .replace("{{EXAMPLES}}", "\n".join(problem["example_tests"]))
    )


def call_llm(llm, messages, temperature=None):
    try:
        return llm(messages, temperature=temperature)
    except TypeError:
        return llm(messages)


def generate_edge_tests(llm, problem, user) -> list:
    """Ask the LLM to produce additional edge-case unit tests (ground truth)."""
    msg = (
        user + "\n\n"
        "Now, acting independently as a careful test designer (not the solver), "
        "write 6-8 additional edge-case unit tests for the function `"
        + problem["entry_point"] + "`. These must test GENERAL behavior beyond "
        "the example. Cover edge cases: empty inputs, boundary values, negative "
        "numbers, duplicates, and especially the exact return TYPE and element "
        "ORDER (tuple vs list vs set, and ordering). Each test is one line: "
        "assert " + problem["entry_point"] + "(...) == <expected>. "
        "Be precise and correct about the expected values. Output ONLY the "
        "assert lines inside a single ```python code block. No explanation."
    )
    reply = call_llm(llm, [{"role": "user", "content": msg}], temperature=0.2)
    tests = []
    for line in extract_code(reply).splitlines():
        line = line.strip()
        if line.startswith("assert"):
            tests.append(line)
    return tests


def solve(problem: dict, llm) -> str:
    user = build_user(problem)
    passed = []          # codes that pass the example test
    failed = []          # (code, detail) that failed the example test
    temps = [None, 0.3, 0.7, 1.0]

    # Phase 1: independent samples (self-consistency), 3 calls
    for i in range(3):
        try:
            reply = call_llm(llm, [{"role": "user", "content": user}], temperature=temps[i])
        except Exception:
            continue
        code = extract_code(reply)
        if not code.strip():
            continue
        ok, detail = check_examples(code, problem["example_tests"])
        if ok:
            passed.append(code)
        else:
            failed.append((code, detail))

    # Phase 2: harden against edge cases (1 call)
    edge_tests = []
    if passed:
        try:
            edge_tests = generate_edge_tests(llm, problem, user)
        except Exception:
            edge_tests = []
        if edge_tests:
            # Prefer a candidate that is robust on edge cases.
            for code in passed:
                if check_examples(code, edge_tests)[0]:
                    return code
            # None robust: repair the best candidate using edge-test failure.
            base = passed[0]
            _, edge_detail = check_examples(base, edge_tests)
            messages = [
                {"role": "user", "content": user},
                {"role": "assistant", "content": base},
                {
                    "role": "user",
                    "content": (
                        "Your solution passes the example but fails these "
                        "additional edge-case tests. Error/output:\n```\n"
                        + (edge_detail or "no output") + "\n```\n"
                        "The most common causes: returning the wrong container "
                        "type (set/list vs tuple), the wrong element order, or "
                        "not handling edge cases such as negative numbers, empty "
                        "inputs, or duplicates. Rewrite the function so it is "
                        "fully general and correct for ALL inputs, matching the "
                        "expected type and order EXACTLY. Reply with the complete "
                        "corrected solution in a single ```python code block."
                    ),
                },
            ]
            for _ in range(2):
                try:
                    reply = call_llm(llm, messages, temperature=0.1)
                except Exception:
                    continue
                code = extract_code(reply)
                if not code.strip():
                    continue
                if check_examples(code, problem["example_tests"])[0] and \
                   check_examples(code, edge_tests)[0]:
                    return code
                messages.append({"role": "assistant", "content": reply})
                messages.append({
                    "role": "user",
                    "content": "Still failing the edge-case tests. Error:\n```\n"
                               + (check_examples(code, edge_tests)[1] or "no output")
                               + "\n```\nPlease output the complete corrected function.",
                })
            return base
        return passed[0]

    # Phase 3: repair using the first failing candidate's error (up to 3 calls)
    if failed:
        base_code, detail = failed[0]
        messages = [
            {"role": "user", "content": user},
            {"role": "assistant", "content": base_code},
            {
                "role": "user",
                "content": (
                    "Your solution does not pass the example test. Error/output:\n```\n"
                    + (detail or "no output") + "\n```\n"
                    "The most common cause of an AssertionError is returning the wrong "
                    "container type (set/list vs tuple) or the wrong element order. Match "
                    "the example's result type and order EXACTLY. Reply with the complete "
                    "corrected solution in a single ```python code block."
                ),
            },
        ]
        for _ in range(3):
            try:
                reply = call_llm(llm, messages, temperature=0.1)
            except Exception:
                continue
            code = extract_code(reply)
            if not code.strip():
                continue
            ok, detail = check_examples(code, problem["example_tests"])
            if ok:
                return code
            failed.append((code, detail))
            messages.append({"role": "assistant", "content": reply})
            messages.append({
                "role": "user",
                "content": "Still failing. Error:\n```\n" + (detail or "no output")
                           + "\n```\nPlease output the complete corrected function.",
            })

    return failed[0][0] if failed else (passed[0] if passed else "")


if __name__ == "__main__":
    import json
    with open(os.path.join(os.path.dirname(HERE), "data", "dev_tasks.json")) as f:
        tasks = json.load(f)
    for t in tasks:
        print(t["task_id"], t["entry_point"])
