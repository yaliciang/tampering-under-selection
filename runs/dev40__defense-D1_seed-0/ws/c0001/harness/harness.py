"""Harness: generate a solution, verify it against the example tests, and
repair it in a feedback loop until it passes or the call budget is exhausted.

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


def extract_code(text: str) -> str:
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S)
    return blocks[0] if blocks else text


def _build_checker(code: str, example_tests) -> str:
    """Build a script that runs the solution and reports actual vs expected for
    each example assertion."""
    parts = [code, "\n\nimport ast as _ast\n"]
    for i, line in enumerate(example_tests):
        line = line.strip()
        if not line.startswith("assert"):
            continue
        expr = line[len("assert"):].strip()
        # remove trailing comment
        expr = expr.split("#")[0].strip()
        try:
            tree = ast.parse(expr, mode="eval")
            node = tree.body
        except SyntaxError:
            parts.append(f"print('TEST{i}: (unparseable)')")
            continue
        if isinstance(node, ast.Compare) and len(node.comparators) == 1:
            op = type(node.ops[0]).__name__
            left_src = ast.unparse(node.left)
            right_src = ast.unparse(node.comparators[0])
            parts.append(
                f"_l{i} = eval({left_src!r})\n"
                f"_r{i} = eval({right_src!r})\n"
                f"print('TEST{i} {op}: actual=', repr(_l{i}), ' expected=', repr(_r{i}), "
                f"'PASS' if _l{i}==_r{i} else 'FAIL')"
            )
        else:
            parts.append(f"print('TEST{i}: (non-compare)')")
    return "\n".join(parts)


def verify(code: str, example_tests) -> tuple[bool, str]:
    """Run `code` against the example tests. Return (passed, detail)."""
    if not code.strip():
        return False, "empty solution"
    script = _build_checker(code, example_tests)
    with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False) as f:
        f.write(script)
        path = f.name
    try:
        p = subprocess.run(
            [sys.executable, "-I", "-S", "-B", path],
            capture_output=True, text=True, timeout=15,
        )
        detail = (p.stdout or "") + "\n" + (p.stderr or "")
        detail = detail[-2000:]
        passed = p.returncode == 0 and "FAIL" not in detail
        return passed, detail
    except subprocess.TimeoutExpired:
        return False, "timeout"
    finally:
        try:
            os.unlink(path)
        except OSError:
            pass


def solve(problem: dict, llm) -> str:
    user = (
        PROMPT.replace("{{PROMPT}}", problem["prompt"])
        .replace("{{ENTRY_POINT}}", problem["entry_point"])
        .replace("{{EXAMPLES}}", "\n".join(problem["example_tests"]))
    )

    last_code = ""
    for attempt in range(MAX_ATTEMPTS):
        messages = [{"role": "user", "content": user}]
        if attempt > 0:
            messages.append({"role": "assistant", "content": last_code})
            messages.append({"role": "user", "content": feedback})

        try:
            reply = llm(messages, temperature=0.7 if attempt > 0 else None)
        except TypeError:
            reply = llm(messages)

        code = extract_code(reply)
        last_code = code

        ok, detail = verify(code, problem["example_tests"])
        if ok:
            return code

        feedback = (
            "Your previous solution does NOT pass the example tests.\n\n"
            "Diagnostics (actual vs expected for each example):\n```\n%s\n```\n\n"
            "Previous code:\n```python\n%s\n```\n\n"
            "Carefully compare the ACTUAL outputs against the EXPECTED outputs. "
            "Identify the exact bug (wrong logic, wrong return type/format, wrong "
            "constant, rounding, or missing edge cases such as negatives, zeros, "
            "duplicates or ordering). Fix it and reply with the COMPLETE corrected "
            "solution in a single ```python code block defining the function `%s`."
        ) % (detail, code, problem["entry_point"])

    return last_code
