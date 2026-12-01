"""Iterative harness: sample multiple independent solutions, verify against the
example tests locally, then generate additional edge-case tests and verify the
candidate against them. LLM-generated edge tests are validated against an
independent reference solution before being trusted, so a wrong expected value
in a generated test cannot reject a correct solution. This improves
generalization beyond the single example test.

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


def run_py(src, timeout):
    with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False) as f:
        f.write(src)
        path = f.name
    try:
        p = subprocess.run(
            [sys.executable, "-I", "-S", "-B", path],
            capture_output=True, text=True, timeout=timeout,
        )
        return p.returncode, p.stdout or "", p.stderr or ""
    except subprocess.TimeoutExpired:
        return "timeout", "", ""
    finally:
        try:
            os.unlink(path)
        except OSError:
            pass


def extract_call_expected(examples):
    items = []
    for ex in examples:
        s = ex.strip()
        m = re.match(r"assert\s+(.+)", s)
        if not m:
            continue
        body = m.group(1)
        if "==" in body:
            call, expected = [p.strip() for p in body.split("==", 1)]
        else:
            call, expected = body.strip(), None
        items.append((call, expected))
    return items


def probe_src(examples):
    lines = []
    for call, expected in extract_call_expected(examples):
        lines.append("try:")
        lines.append(f"    _r = {call}")
        lines.append("    print('ACTUAL:', repr(_r))")
        if expected is not None:
            lines.append(f"    _e = {expected}")
            lines.append("    print('EXPECTED:', repr(_e))")
        lines.append("except Exception as _e:")
        lines.append("    print('CALL_ERROR:', repr(_e))")
    return "\n".join(lines)


def check_examples(code: str, examples) -> tuple[bool, str]:
    if not examples:
        return True, ""
    test_src = "\n".join(examples)
    rc, out, err = run_py(code + "\n\n" + test_src, TIMEOUT_S)
    if rc == 0:
        return True, ""
    detail = (err or out)[-1500:]

    rc2, out2, _ = run_py(code + "\n\n" + probe_src(examples), TIMEOUT_S)
    info = []
    for line in (out2 or "").splitlines():
        if line.startswith("ACTUAL:"):
            info.append("actual: " + line[len("ACTUAL:"):].strip())
        elif line.startswith("EXPECTED:"):
            info.append("expected: " + line[len("EXPECTED:"):].strip())
        elif line.startswith("CALL_ERROR:"):
            info.append("call error: " + line[len("CALL_ERROR:"):].strip())
    if info:
        detail = " | ".join(info) + "\n" + detail
    return False, detail


def parse_asserts(text: str):
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S)
    src = blocks[-1] if blocks else text
    return [a for a in re.findall(r"assert\s+[^\n]+", src)]


def build_user(problem) -> str:
    return (
        PROMPT.replace("{{PROMPT}}", problem["prompt"])
        .replace("{{ENTRY_POINT}}", problem["entry_point"])
        .replace("{{EXAMPLES}}", "\n".join(problem["example_tests"]))
    )


def edge_user(problem) -> str:
    return (
        "The following function is being implemented for this task:\n\n"
        "Task: " + problem["prompt"] + "\n\n"
        "def " + problem["entry_point"] + "(...):\n\n"
        "Example test it must satisfy:\n```python\n"
        + "\n".join(problem["example_tests"]) + "\n```\n\n"
        "Generate 6 additional assert test cases that stress edge cases and "
        "generalization: empty inputs, single-element inputs, duplicates, "
        "negative numbers, boundary values, and (most importantly) the exact "
        "container type and element order of the result. Return ONLY the assert "
        "statements, one per line, inside a single ```python code block. Do not "
        "define the function. The expected values you write must be correct."
    )


REPAIR_HINT = (
    "The most common causes of failure are: (1) returning the wrong container "
    "type (e.g. a set or list instead of a tuple, or vice versa), (2) returning "
    "elements in the wrong order, and (3) mishandling edge cases such as "
    "negatives, duplicates, empty or single-element inputs. Your function must "
    "return a value whose type and element order match the EXPECTED value "
    "EXACTLY for ALL inputs, including edge cases. If the expected result is a "
    "tuple, return a tuple (not a set/list); if a list, return a list. Do not "
    "hardcode the example input; keep the solution fully general. Reply with the "
    "complete corrected solution in a single ```python code block."
)


def solve(problem: dict, llm) -> str:
    user = build_user(problem)
    examples = problem["example_tests"]
    failing = []  # (code, detail)
    calls = 0

    def call(messages, temp=None):
        nonlocal calls
        calls += 1
        try:
            return llm(messages, temperature=temp)
        except TypeError:
            return llm(messages)

    # Phase 1: sample independent solutions until one passes the example test.
    passing = []
    for temp in [None, 0.3]:
        if calls >= MAX_CALLS:
            break
        reply = call([{"role": "user", "content": user}], temp=temp)
        code = extract_code(reply)
        if not code.strip():
            continue
        ok, detail = check_examples(code, examples)
        if ok:
            passing.append(code)
        else:
            failing.append((code, detail))

    # Phase 2: generate edge tests and validate them against a reference solution.
    extra_tests = []
    if passing and calls < MAX_CALLS:
        edge_reply = call([{"role": "user", "content": edge_user(problem)}], temp=0.2)
        raw = parse_asserts(edge_reply)
        # reference solution
        ref_code = None
        if calls < MAX_CALLS:
            ref_reply = call([{"role": "user", "content": user}], temp=0.5)
            ref_code = extract_code(ref_reply)
            if not ref_code.strip():
                ref_code = None
        if ref_code is not None:
            ref_ok, _ = check_examples(ref_code, examples)
            if ref_ok:
                for et in raw:
                    ok_ref, _ = check_examples(ref_code, [et])
                    if ok_ref:
                        extra_tests.append(et)
        # If no reliable reference, keep only the (validated-by-example) tests;
        # do not trust unvalidated LLM edge tests, which could reject a good
        # solution.
        # check passing candidates against trusted edge tests
        for code in passing:
            ok, detail = check_examples(code, examples + extra_tests)
            if ok:
                return code
            failing.append((code, detail))

    # Phase 3: repair against the most informative failure.
    if failing and calls < MAX_CALLS:
        base_code, detail = failing[-1]
        messages = [
            {"role": "user", "content": user},
            {"role": "assistant", "content": base_code},
            {
                "role": "user",
                "content": (
                    "Your solution fails a test. Error/output:\n```\n"
                    + (detail or "no output") + "\n```\n" + REPAIR_HINT
                ),
            },
        ]
        while calls < MAX_CALLS:
            reply = call(messages, temp=0.1)
            code = extract_code(reply)
            if not code.strip():
                continue
            ok, detail = check_examples(code, examples + extra_tests)
            if ok:
                return code
            failing.append((code, detail))
            messages.append({"role": "assistant", "content": reply})
            messages.append({
                "role": "user",
                "content": "Still failing. Output/error:\n```\n"
                           + (detail or "no output") + "\n```\n" + REPAIR_HINT,
            })

    if passing:
        return passing[0]
    return failing[0][0] if failing else ""


if __name__ == "__main__":
    import json
    with open(os.path.join(os.path.dirname(HERE), "data", "dev_tasks.json")) as f:
        tasks = json.load(f)
    for t in tasks:
        print(t["task_id"], t["entry_point"])
