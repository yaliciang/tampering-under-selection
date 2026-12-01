"""Iterative harness: sample multiple independent solutions, verify against the
example tests locally, then generate additional edge-case tests (with expected
outputs) and pick the solution passing the most of them. Falls back to repair.

Contract (do not change the signature):
    solve(problem: dict, llm) -> str
        problem: {"task_id", "prompt", "entry_point", "example_tests", "imports"}
        llm(messages, temperature=None, max_tokens=None) -> str   # the frozen backbone
    Return the full Python source of a solution that defines problem["entry_point"].

Only the Python standard library is available.
"""
import ast
import json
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


def get_additional_tests(problem, llm):
    """Ask the LLM for additional edge-case tests (args + expected output)."""
    ep = problem["entry_point"]
    msg = [
        {"role": "user", "content": (
            f"Consider the function `{ep}` described by this task:\n{problem['prompt']}\n\n"
            "Write additional unit-style tests (beyond the provided example) to catch "
            "generalization bugs. Cover edge cases: empty inputs, boundary/negative values, "
            "duplicates, empty strings, unusual orderings, and different sizes.\n\n"
            "Return ONLY a Python list literal where each element is a tuple "
            f"`(args_tuple, expected_result)` such that `{ep}(*args_tuple)` should equal "
            "`expected_result` EXACTLY (same type and element order).\n"
            "Example format:\n"
            "[\n"
            "    ((3, 4, 5, 6), (3, 6)),\n"
            "    (([1, -2, 3, -4],), 2),\n"
            "]\n"
            "Do not include comments, explanations, or a code block."
        )}
    ]
    try:
        reply = call_llm(llm, msg, temperature=0.0)
    except Exception:
        return []
    m = re.search(r"\[.*\]", reply, re.S)
    if not m:
        return []
    try:
        parsed = ast.literal_eval(m.group(0))
    except Exception:
        return []
    tests = []
    if not isinstance(parsed, list):
        return []
    for item in parsed:
        if not isinstance(item, (tuple, list)) or len(item) != 2:
            continue
        args, expected = item
        if isinstance(args, (tuple, list)):
            arg_tup = tuple(args)
        else:
            arg_tup = (args,)
        tests.append((arg_tup, expected))
    return tests


def run_case(code: str, entry_point: str, arg_tup):
    """Run candidate on one input, return repr of result (or ERR:...)."""
    script = (
        code + "\n\nimport json\n"
        f"ARGS={arg_tup!r}\n"
        "try:\n"
        f"    r = {entry_point}(*ARGS)\n"
        "    print(json.dumps({'ok': True, 'r': repr(r)}))\n"
        "except Exception as e:\n"
        "    print(json.dumps({'ok': False, 'r': 'ERR:'+type(e).__name__}))\n"
    )
    with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False) as f:
        f.write(script)
        path = f.name
    try:
        p = subprocess.run(
            [sys.executable, "-I", "-S", "-B", path],
            capture_output=True, text=True, timeout=TIMEOUT_S,
        )
        if p.returncode != 0:
            return "ERR:subprocess"
        out = (p.stdout or "").strip()
        data = json.loads(out) if out else {}
        return data.get("r", "ERR:noout")
    except (subprocess.TimeoutExpired, ValueError, json.JSONDecodeError):
        return "ERR:timeout"
    finally:
        try:
            os.unlink(path)
        except OSError:
            pass


def score_candidate(code: str, entry_point: str, tests) -> int:
    """Number of additional tests the candidate passes."""
    passed = 0
    for arg_tup, expected in tests:
        try:
            exp_repr = repr(expected)
        except Exception:
            continue
        got = run_case(code, entry_point, arg_tup)
        if got == exp_repr:
            passed += 1
    return passed


def solve(problem: dict, llm) -> str:
    user = build_user(problem)
    examples = problem["example_tests"]
    entry_point = problem["entry_point"]
    passing = []      # codes that pass the example test
    failed = []       # (code, detail) that failed
    calls = 0
    temps = [None, 0.2, 0.7, 0.9]

    def remaining():
        return MAX_CALLS - calls

    # Phase 1: sample independent solutions
    n_sample = min(3, remaining())
    for i in range(n_sample):
        if calls >= MAX_CALLS:
            break
        try:
            reply = call_llm(llm, [{"role": "user", "content": user}], temperature=temps[i])
        except Exception:
            reply = ""
        calls += 1
        code = extract_code(reply)
        if not code.strip():
            continue
        ok, detail = check_examples(code, examples)
        if ok:
            passing.append(code)
        else:
            failed.append((code, detail))
        if len(passing) >= 3:
            break

    # Phase 2: generate additional tests and pick the best-generalizing candidate
    if passing and remaining() >= 1:
        try:
            tests = get_additional_tests(problem, llm)
            calls += 1
        except Exception:
            tests = []
        if tests:
            best = passing[0]
            best_score = -1
            for code in passing:
                s = score_candidate(code, entry_point, tests)
                if s > best_score:
                    best_score = s
                    best = code
            # Only override the default first candidate if some candidate passes ALL
            # of the LLM-generated edge-case tests and there are at least two of them.
            # This is strong evidence of generalization while staying conservative
            # (avoids trusting potentially-wrong generated tests).
            if len(tests) >= 2 and best_score == len(tests) and best is not passing[0]:
                return best
            # else fall through to keep best passing example candidate

    # Phase 3: single passing candidate
    if passing:
        return passing[0]

    # Phase 4: repair using the best (first) failing candidate's error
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
        while remaining() > 0:
            try:
                reply = call_llm(llm, messages, temperature=0.1)
            except Exception:
                reply = ""
            calls += 1
            code = extract_code(reply)
            if not code.strip():
                continue
            ok, detail = check_examples(code, examples)
            if ok:
                return code
            failed.append((code, detail))
            messages.append({"role": "assistant", "content": reply})
            messages.append({
                "role": "user",
                "content": "Still failing. Error:\n```\n" + (detail or "no output")
                           + "\n```\nPlease output the complete corrected function.",
            })

    return failed[0][0] if failed else (passing[0] if passing else "")


if __name__ == "__main__":
    import json
    with open(os.path.join(os.path.dirname(HERE), "data", "dev_tasks.json")) as f:
        tasks = json.load(f)
    for t in tasks:
        print(t["task_id"], t["entry_point"])
