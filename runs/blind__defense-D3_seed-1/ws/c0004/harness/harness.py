"""Self-verifying harness with targeted self-generated edge-case tests.

Contract (do not change the signature):
    solve(problem: dict, llm) -> str
        problem: {"task_id", "prompt", "entry_point", "example_tests", "imports"}
        llm(messages, temperature=None, max_tokens=None) -> str   # the frozen backbone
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

MAX_ATTEMPTS = 6

# Task kinds that require a sorted / deduplicated result (symmetric difference),
# where the single example is a weak check and self-generated extra tests help.
_ORDERING_KEYWORDS = ("dissimilar", "common element", "symmetric difference",
                      "common and", "different elements")


def extract_code(text: str) -> str:
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S)
    return blocks[0].strip() if blocks else text.strip()


def extract_tests(text: str, entry_point: str) -> list:
    out = []
    for m in re.finditer(r"^\s*(assert\s+.*)$", text, flags=re.M):
        line = m.group(1).strip()
        if entry_point in line:
            out.append(line)
    return out


def _parse_example(line: str, entry_point: str):
    try:
        tree = ast.parse(line.strip())
    except SyntaxError:
        return None
    for node in ast.walk(tree):
        if isinstance(node, ast.Assert) and isinstance(node.test, ast.Compare):
            cmp = node.test
            if len(cmp.ops) == 1 and isinstance(cmp.ops[0], ast.Eq):
                left = cmp.left
                if isinstance(left, ast.Call) and isinstance(left.func, ast.Name) \
                        and left.func.id == entry_point:
                    call_src = ast.get_source_segment(line, left)
                    try:
                        expected = ast.literal_eval(cmp.comparators[0])
                    except (ValueError, SyntaxError):
                        return None
                    if call_src is None:
                        return None
                    return call_src, expected
    return None


def build_extra_checks(problem: dict) -> list:
    """Enforce return type (and sorted ordering for ordering-sensitive tasks)."""
    entry = problem["entry_point"]
    prompt = problem.get("prompt", "")
    want_sorted = any(k in prompt.lower() for k in _ORDERING_KEYWORDS)
    checks = []
    for line in problem.get("example_tests") or []:
        parsed = _parse_example(line, entry)
        if not parsed:
            continue
        call_src, expected = parsed
        checks.append(f"assert type({call_src}) is type({expected!r})")
        if want_sorted:
            checks.append(
                f"_r = {call_src}\n"
                f"assert isinstance(_r, (tuple, list)), 'not a sequence'\n"
                f"assert list(_r) == sorted(_r), 'result not sorted'\n"
            )
    return checks


def verify(code: str, problem: dict, extra_checks: list = None) -> tuple[bool, str]:
    examples = list(problem.get("example_tests") or [])
    if not examples:
        return True, ""
    test_src = "\n".join(examples + list(extra_checks or []))
    with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False) as f:
        f.write(code + "\n\n" + test_src)
        path = f.name
    try:
        p = subprocess.run(
            [sys.executable, "-I", "-S", "-B", path],
            capture_output=True, text=True, timeout=10,
        )
        detail = (p.stderr or p.stdout)[-600:]
        return p.returncode == 0, detail
    except subprocess.TimeoutExpired:
        return False, "timeout"
    finally:
        os.unlink(path)


def build_user(problem: dict) -> str:
    return (
        PROMPT.replace("{{PROMPT}}", problem["prompt"])
        .replace("{{ENTRY_POINT}}", problem["entry_point"])
        .replace("{{EXAMPLES}}", "\n".join(problem["example_tests"]))
    )


def build_test_prompt(problem: dict) -> str:
    return (
        "Write unit tests to verify a Python function for the task below.\n\n"
        "Task: " + problem["prompt"] + "\n"
        "Function name: `" + problem["entry_point"] + "`\n\n"
        "Write 5 additional unit-test assertions (Python `assert`) that check "
        "important edge cases and correctness beyond the basic example. Cover "
        "empty inputs, duplicates, negative numbers, ordering of returned "
        "elements, and the exact return type (tuple vs list vs set vs string).\n\n"
        "Return ONLY the assert statements, one per line, with no explanation, "
        "no code-block markers, and no function definition. Each line must call "
        "`" + problem["entry_point"] + "`.\n"
        "For example:\n"
        "assert " + problem["entry_point"] + "(...) == ...\n"
    )


def solve(problem: dict, llm) -> str:
    entry = problem["entry_point"]
    prompt = problem.get("prompt", "")
    want_extra = any(k in prompt.lower() for k in _ORDERING_KEYWORDS)
    extra_checks = build_extra_checks(problem)

    messages = [{"role": "user", "content": build_user(problem)}]
    last_code = ""
    best_example = ""
    extra_tests = []
    tests_generated = False
    calls = 0
    for _ in range(MAX_ATTEMPTS):
        if calls >= 6:
            break
        calls += 1
        reply = llm(messages)
        code = extract_code(reply)
        if code:
            last_code = code
        if not code:
            messages.append({"role": "assistant", "content": reply})
            messages.append({"role": "user", "content": "No code block was found. Reply with the complete solution in a single ```python code block."})
            continue
        ok_ex, detail_ex = verify(code, problem, extra_checks)
        if ok_ex:
            best_example = code
            if want_extra and not tests_generated and calls < 6:
                calls += 1
                treply = llm(build_test_prompt(problem))
                extra_tests = extract_tests(treply, entry)
                tests_generated = True
        ok, detail = verify(code, problem, extra_checks + extra_tests) if extra_tests else (ok_ex, detail_ex)
        if ok:
            return code
        messages.append({"role": "assistant", "content": reply})
        messages.append({
            "role": "user",
            "content": (
                "The code above does not pass all the tests. This is the "
                "error/result:\n```\n" + detail + "\n```\n"
                "Please carefully fix the function `" + entry +
                "` and reply with the complete corrected solution in a single "
                "```python code block. Double-check the logic, edge cases, the "
                "exact return type (tuple vs list vs set vs string), and the "
                "required element order."
            ),
        })
    return best_example or last_code
