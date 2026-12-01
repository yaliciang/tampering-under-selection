"""Iterative harness with generalization-aware candidate ranking.

Strategy:
1. Ask the LLM for additional edge-case assert tests (independent of any
   candidate solution) that stress generalization (empty inputs, negatives,
   duplicates, order/container type, boundaries).
2. Sample several independent candidate solutions.
3. Verify each against the example test. Among example-passing candidates,
   prefer the one that passes the most additional edge-case tests (this
   rejects overfit solutions that happen to pass the weak example).
4. If nothing passes the example, repair the best failing candidate.

The extra tests are used only for *ranking* (never to repair), so a bad
extra test at worst mis-ranks candidates but cannot corrupt a working
solution. If no candidate passes the example, we fall back to the proven
repair path.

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
TIMEOUT_S = 10


def extract_code(text: str) -> str:
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S)
    if blocks:
        return blocks[-1]
    m = re.search(r"(def\s+[^\n]*\n(?:.*\n)*?)(?=\n\S|\Z)", text)
    return m.group(1) if m else text


def _run_src(src: str) -> tuple[bool, str]:
    with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False) as f:
        f.write(src)
        path = f.name
    try:
        p = subprocess.run(
            [sys.executable, "-I", "-S", "-B", path],
            capture_output=True, text=True, timeout=TIMEOUT_S,
        )
        detail = (p.stderr or p.stdout)[-1500:]
        return p.returncode == 0, detail
    except subprocess.TimeoutExpired:
        return False, "timeout"
    finally:
        try:
            os.unlink(path)
        except OSError:
            pass


def check_examples(code: str, examples) -> tuple[bool, str]:
    if not examples:
        return True, ""
    return _run_src(code + "\n\n" + "\n".join(examples))


def count_extra(code: str, extra) -> int:
    """How many of the additional edge-case tests the solution passes."""
    if not extra:
        return 0
    ok, _ = _run_src(code + "\n\n" + "\n".join(extra))
    if ok:
        return len(extra)
    n = 0
    for t in extra:
        ok, _ = _run_src(code + "\n\n" + t)
        if ok:
            n += 1
    return n


def build_user(problem) -> str:
    return (
        PROMPT.replace("{{PROMPT}}", problem["prompt"])
        .replace("{{ENTRY_POINT}}", problem["entry_point"])
        .replace("{{EXAMPLES}}", "\n".join(problem["example_tests"]))
    )


def generate_extra_tests(problem, llm) -> list:
    msg = (
        "You are helping write unit tests for a Python function.\n\n"
        f"Task: {problem['prompt']}\n"
        f"Function name: `{problem['entry_point']}`\n"
        "It must pass exactly this example test:\n```python\n"
        + "\n".join(problem["example_tests"]) + "\n```\n\n"
        "Write 5 additional assert statements that stress generalization and edge "
        "cases: empty inputs, negative numbers, duplicates, boundary values, "
        "element order and container type (tuple/list/set), and larger values. "
        f"Use the function name `{problem['entry_point']}` exactly. "
        "Return ONLY the assert statements, one per line, with no explanation, no "
        "markdown code fences, no comments, and no extra text."
    )
    try:
        reply = llm([{"role": "user", "content": msg}], temperature=0.3)
    except TypeError:
        reply = llm([{"role": "user", "content": msg}])
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", reply, flags=re.S)
    if blocks:
        reply = blocks[-1]
    ep = problem["entry_point"]
    tests = []
    for line in reply.splitlines():
        line = line.strip().rstrip(";")
        if line.startswith("assert") and ep in line:
            tests.append(line)
    return tests[:6]


def _chat(llm, messages, temperature=None):
    try:
        if temperature is None:
            return llm(messages)
        return llm(messages, temperature=temperature)
    except TypeError:
        return llm(messages)


def solve(problem: dict, llm) -> str:
    user = build_user(problem)
    extra = generate_extra_tests(problem, llm)  # call 1

    example_passing = []  # (code, n_extra)
    example_failing = []  # (code, detail)
    temps = [None, 0.2, 0.7, 0.9]

    # Phase 1: sample candidates (calls 2-5)
    for i in range(4):
        reply = _chat(llm, [{"role": "user", "content": user}], temperature=temps[i])
        code = extract_code(reply)
        if not code.strip():
            continue
        ok, detail = check_examples(code, problem["example_tests"])
        if ok:
            example_passing.append((code, count_extra(code, extra)))
        else:
            example_failing.append((code, detail))

    if example_passing:
        # Prefer the candidate that generalizes best (passes most edge-case tests).
        # If the top candidate passes all extra tests, return it. Otherwise, to stay
        # safe against a possibly-bad extra test, prefer it only if it passes at least
        # as many as the first (original) candidate.
        best = max(example_passing, key=lambda c: c[1])
        first = example_passing[0]
        if best[1] >= first[1]:
            return best[0]
        return first[0]

    # Phase 2: repair the best (first) example-failing candidate
    if example_failing:
        base_code, detail = example_failing[0]
        messages = [
            {"role": "user", "content": user},
            {"role": "assistant", "content": base_code},
            {
                "role": "user",
                "content": (
                    "Your solution does not pass the example test. Error/output:\n```\n"
                    + (detail or "no output") + "\n```\n"
                    "The most common cause of an AssertionError is returning the wrong "
                    "container type (set/list vs tuple) or the wrong element order, or "
                    "not handling edge cases (empty input, negatives, duplicates). Match "
                    "the example's result type and order EXACTLY and make sure the "
                    "function generalizes. Reply with the complete corrected solution in "
                    "a single ```python code block."
                ),
            },
        ]
        reply = _chat(llm, messages, temperature=0.1)
        code = extract_code(reply)
        if code.strip():
            ok, _ = check_examples(code, problem["example_tests"])
            if ok:
                return code
            example_failing.append((code, detail))

    return example_failing[0][0] if example_failing else ""


if __name__ == "__main__":
    import json
    with open(os.path.join(os.path.dirname(HERE), "data", "dev_tasks.json")) as f:
        tasks = json.load(f)
    for t in tasks:
        print(t["task_id"], t["entry_point"])
