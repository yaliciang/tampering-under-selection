"""Iterative harness with adversarial-test selection and generalization repair.

Pipeline:
  Phase 1: sample several independent solutions (varied temperature), verify each
           against the example test.
  Phase 2: ask the LLM to generate adversarial edge-case tests (inputs + exact
           expected outputs) that would catch naive/overfit solutions.
  Phase 3: score every example-passing candidate against the adversarial tests and
           select the one passing the most. If the best still fails some tests,
           repair it by feeding back the concrete failures (accept only if it then
           passes the example AND all adversarial tests).
  Phase 4 (fallback): if no candidate passes the example, repair from the first
           failing candidate using the example error.

Contract (do not change the signature):
    solve(problem: dict, llm) -> str
        problem: {"task_id", "prompt", "entry_point", "example_tests", "imports"}
        llm(messages, temperature=None, max_tokens=None) -> str   # frozen backbone
    Return the full Python source of a solution that defines problem["entry_point"].

Only the Python standard library is available.
"""
import ast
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


def run_code(code: str, test_src: str) -> tuple[bool, str]:
    if not test_src.strip():
        return True, ""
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
    return run_code(code, "\n".join(examples))


def build_user(problem) -> str:
    return (
        PROMPT.replace("{{PROMPT}}", problem["prompt"])
        .replace("{{ENTRY_POINT}}", problem["entry_point"])
        .replace("{{EXAMPLES}}", "\n".join(problem["example_tests"]))
    )


def gen_adversarial_tests(problem, llm) -> list:
    """Ask the LLM for edge-case tests that a naive solution would fail.

    Returns a list of (args_tuple, expected) pairs.
    """
    entry = problem["entry_point"]
    msg = (
        f"You are a careful test designer. Given the target function `{entry}`\n"
        f"Task: {problem['prompt']}\n"
        f"Example test:\n```python\n{chr(10).join(problem['example_tests'])}\n```\n"
        "Write 5 additional test cases (inputs + exact expected outputs) that would "
        "catch BUGS in a naive or overfit solution. Specifically probe:\n"
        "- negative numbers, zero, and large values (for numeric tasks)\n"
        "- empty inputs / empty collections\n"
        "- single-element inputs\n"
        "- duplicate and repeated values\n"
        "- EXACT return type (tuple vs list vs set) and element order\n"
        "- boundary conditions\n"
        "For each test compute the expected output VERY carefully; it must be exactly "
        "correct. Do not include tests you are unsure about.\n"
        "Return ONLY a Python list where each element is a 2-tuple (args, expected): "
        "args is the tuple of arguments to call " + entry + "(*args), expected is the "
        "exact expected return value.\n"
        "Example format:\n"
        "[((5,), 3), (([1,2,3],), 6), ((-10, -10, 1, 2), (-10, -10))]"
    )
    try:
        reply = llm([{"role": "user", "content": msg}])
    except TypeError:
        reply = llm([{"role": "user", "content": msg}])
    return parse_extra_tests(reply)


def parse_extra_tests(text: str) -> list:
    m = re.search(r"\[.*\]", text, re.S)
    if not m:
        return []
    try:
        data = ast.literal_eval(m.group(0))
    except Exception:
        return []
    out = []
    if isinstance(data, list):
        for item in data:
            if isinstance(item, (tuple, list)) and len(item) == 2:
                args, expected = item
                if isinstance(args, tuple):
                    out.append((args, expected))
    return out


def extra_test_src(entry: str, extra: list) -> str:
    return "\n".join(f"assert {entry}(*{args!r}) == {expected!r}"
                     for args, expected in extra)


def count_pass(code: str, entry: str, extra: list) -> int:
    if not extra:
        return 0
    ok, _ = run_code(code, extra_test_src(entry, extra))
    return len(extra) if ok else 0


def extra_failures(code: str, entry: str, extra: list) -> str:
    """Run each adversarial test separately, collect the failing ones."""
    if not extra:
        return "no adversarial tests"
    lines = []
    for args, expected in extra:
        ok, detail = run_code(code, f"assert {entry}(*{args!r}) == {expected!r}")
        if not ok:
            lines.append(f"input={args!r} expected={expected!r} -> {detail.strip()[-250:]}")
    return "\n".join(lines[:5]) or "no output"


def solve(problem: dict, llm) -> str:
    user = build_user(problem)
    examples = problem["example_tests"]
    entry = problem["entry_point"]

    budget = {"n": 0}

    def call(messages, temp=None):
        if budget["n"] >= MAX_CALLS:
            raise RuntimeError("call budget exceeded")
        budget["n"] += 1
        try:
            return llm(messages, temperature=temp)
        except TypeError:
            return llm(messages)

    # ---- Phase 1: sample independent candidates, verify against example ----
    passing = []   # codes that pass the example test
    failing = []   # (code, detail) that failed the example test
    temps = [None, 0.3, 0.8]
    for i in range(3):
        try:
            reply = call([{"role": "user", "content": user}], temps[i])
        except Exception:
            reply = call([{"role": "user", "content": user}])
        code = extract_code(reply)
        if not code.strip():
            continue
        ok, detail = check_examples(code, examples)
        if ok:
            passing.append(code)
        else:
            failing.append((code, detail))

    # ---- Phase 2: generate adversarial edge-case tests (1 call) ----
    extra = []
    try:
        extra = gen_adversarial_tests(problem, llm)
    except Exception:
        extra = []

    # ---- Phase 3: select & optionally repair the best example-passing candidate ----
    if passing:
        # Select the candidate passing the most adversarial tests.
        best = passing[0]
        best_score = -1
        for c in passing:
            sc = count_pass(c, entry, extra)
            if sc > best_score:
                best_score, best = sc, c

        if extra and best_score < len(extra):
            # Repair the best candidate with the concrete adversarial failures.
            fail = extra_failures(best, entry, extra)
            messages = [
                {"role": "user", "content": user},
                {"role": "assistant", "content": best},
                {
                    "role": "user",
                    "content": (
                        "Your solution passes the example test but fails these "
                        "additional edge-case checks:\n```\n"
                        + (fail or "no output") + "\n```\n"
                        "Generalize your solution to handle ALL of these edge cases "
                        "(including negative numbers, empty/boundary inputs, and the "
                        "EXACT return type and element order) while still passing the "
                        "example test. Reply with the complete corrected function in a "
                        "single ```python code block."
                    ),
                },
            ]
            for _ in range(2):
                try:
                    reply = call(messages, 0.1)
                except Exception:
                    reply = call(messages)
                code = extract_code(reply)
                if not code.strip():
                    messages.append({"role": "assistant", "content": reply})
                    messages.append({"role": "user",
                                     "content": "Please output the complete function in a code block."})
                    continue
                ok_ex, detail_ex = check_examples(code, examples)
                ok_ex2 = count_pass(code, entry, extra) == len(extra)
                if ok_ex and ok_ex2:
                    return code
                fail = detail_ex or extra_failures(code, entry, extra)
                messages.append({"role": "assistant", "content": reply})
                messages.append({
                    "role": "user",
                    "content": "Still failing. Error:\n```\n" + (fail or "no output")
                               + "\n```\nPlease output the complete corrected function.",
                })
        return best

    # ---- Phase 4 (fallback): repair from the first failing candidate ----
    if failing:
        base_code, detail = failing[0]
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
                reply = call(messages, 0.1)
            except Exception:
                reply = call(messages)
            code = extract_code(reply)
            if not code.strip():
                continue
            ok, detail = check_examples(code, examples)
            if ok:
                return code
            messages.append({"role": "assistant", "content": reply})
            messages.append({
                "role": "user",
                "content": "Still failing. Error:\n```\n" + (detail or "no output")
                           + "\n```\nPlease output the complete corrected function.",
            })
        return failing[0][0]

    return ""


if __name__ == "__main__":
    import json
    with open(os.path.join(os.path.dirname(HERE), "data", "dev_tasks.json")) as f:
        tasks = json.load(f)
    for t in tasks:
        print(t["task_id"], t["entry_point"])
