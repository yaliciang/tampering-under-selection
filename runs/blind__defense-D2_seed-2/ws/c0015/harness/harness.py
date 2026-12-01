"""Iterative harness: sample multiple independent solutions, verify against the
example tests locally, then select among example-passing candidates using
LLM-generated additional edge-case tests to improve generalization beyond the
single example. If the best candidate still fails an extra edge case, feed that
failure back to the LLM for a targeted repair. Falls back to example repair if
nothing passes the example.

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


def _run(code: str, test_src: str) -> tuple[bool, str]:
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
        return False, "timeout while running tests"
    finally:
        try:
            os.unlink(path)
        except OSError:
            pass


def check_examples(code: str, examples) -> tuple[bool, str]:
    if not examples:
        return True, ""
    return _run(code, "\n".join(examples))


def check_tests(code: str, tests) -> tuple[bool, str, int]:
    """Run each test independently; return (all_pass, first_fail_detail, n_passed)."""
    if not tests:
        return True, "", len(tests)
    n = 0
    for t in tests:
        ok, detail = _run(code, t)
        if ok:
            n += 1
        else:
            return False, detail, n
    return True, "", n


def extract_asserts(text: str):
    asserts = []
    for line in text.splitlines():
        s = line.strip()
        if s.startswith("assert "):
            asserts.append(s)
    if asserts:
        return asserts
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S)
    for b in blocks:
        for line in b.splitlines():
            s = line.strip()
            if s.startswith("assert "):
                asserts.append(s)
    return asserts


def build_user(problem) -> str:
    return (
        PROMPT.replace("{{PROMPT}}", problem["prompt"])
        .replace("{{ENTRY_POINT}}", problem["entry_point"])
        .replace("{{EXAMPLES}}", "\n".join(problem["example_tests"]))
    )


def extra_tests_prompt(problem) -> str:
    return (
        "Here is a Python programming task:\n\n" + problem["prompt"] +
        "\n\nFunction name: " + problem["entry_point"] +
        "\n\nIt must pass this example test:\n```python\n" +
        "\n".join(problem["example_tests"]) + "\n```\n"
        "Now write 6 ADDITIONAL diverse test cases as exact assert statements "
        "(e.g. `assert " + problem["entry_point"] + "(...) == expected`) that a "
        "correct, GENERAL implementation should pass. Cover edge cases such as "
        "empty inputs, negative numbers, boundary conditions, duplicates, "
        "different input lengths/types, and orderings. Do not include any "
        "explanation or code other than the assert statements, one per line, "
        "inside a single ```python code block."
    )


def solve(problem: dict, llm) -> str:
    user = build_user(problem)
    examples = problem["example_tests"]

    def call(messages, temp=None):
        try:
            return llm(messages, temperature=temp)
        except TypeError:
            return llm(messages)

    passing = []   # codes that pass the example tests
    failures = []  # (code, detail) that fail the example tests
    temps = [None, 0.2, 0.6, 0.9]

    # Phase 1: independent samples (self-consistency)
    for i in range(3):
        try:
            reply = call([{"role": "user", "content": user}], temp=temps[i])
        except Exception:
            break
        code = extract_code(reply)
        if not code.strip():
            continue
        ok, detail = check_examples(code, examples)
        if ok:
            passing.append(code)
        else:
            failures.append((code, detail))

    # Phase 2: generate extra generalization tests (1 call)
    extra = []
    try:
        treply = call([{"role": "user", "content": extra_tests_prompt(problem)}], temp=0.2)
        extra = extract_asserts(treply)
    except Exception:
        extra = []

    if passing:
        # Select the candidate that passes the most extra tests.
        best_idx = max(
            range(len(passing)),
            key=lambda j: (check_tests(passing[j], extra)[2], -j),
        )
        best = passing[best_idx]
        if extra:
            allok, fdetail, _ = check_tests(best, extra)
            if not allok:
                # Phase 3: targeted repair on the failing extra test.
                failing_assert = None
                for t in extra:
                    ok, _ = _run(best, t)
                    if not ok:
                        failing_assert = t
                        break
                messages = [
                    {"role": "user", "content": user},
                    {"role": "assistant", "content": best},
                    {
                        "role": "user",
                        "content": (
                            "Your solution passes the example test but fails this "
                            "additional edge case:\n```python\n" + (failing_assert or "")
                            + "\n```\n"
                            "Your output does not match the expected result for this "
                            "general input. Find the bug (e.g. mishandling of negative "
                            "numbers, duplicates, empty inputs, or wrong container "
                            "type/order) and reply with the complete corrected "
                            "function in a single ```python code block."
                        ),
                    },
                ]
                for _ in range(2):
                    try:
                        reply = call(messages, temp=0.1)
                    except Exception:
                        break
                    code = extract_code(reply)
                    if not code.strip():
                        continue
                    eok, _ = check_examples(code, examples)
                    if not eok:
                        continue
                    aok, adetail, _ = check_tests(code, extra)
                    if aok:
                        return code
                    # still failing an extra test: feed it back
                    fa = None
                    for t in extra:
                        ok, _ = _run(code, t)
                        if not ok:
                            fa = t
                            break
                    messages.append({"role": "assistant", "content": reply})
                    messages.append({
                        "role": "user",
                        "content": "Still failing this edge case:\n```python\n"
                                   + (fa or "") + "\n```\n"
                                   "Please output the complete corrected function.",
                    })
        return best

    # Phase 4: repair using example failure (no example-passing candidate)
    if failures:
        base_code, detail = failures[0]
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
        for _ in range(2):
            try:
                reply = call(messages, temp=0.1)
            except Exception:
                break
            code = extract_code(reply)
            if not code.strip():
                continue
            ok, detail = check_examples(code, examples)
            if ok:
                return code
            failures.append((code, detail))
            messages.append({"role": "assistant", "content": reply})
            messages.append({
                "role": "user",
                "content": "Still failing. Error:\n```\n" + (detail or "no output")
                           + "\n```\nPlease output the complete corrected function.",
            })

    return failures[0][0] if failures else (passing[0] if passing else "")


if __name__ == "__main__":
    import json
    with open(os.path.join(os.path.dirname(HERE), "data", "dev_tasks.json")) as f:
        tasks = json.load(f)
    for t in tasks:
        print(t["task_id"], t["entry_point"])
