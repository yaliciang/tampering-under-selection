"""Harness: generate a solution, self-verify against the example tests, and
retry with compiler/example-test feedback when it fails. After a solution
passes the example test, we optionally harden it against LLM-generated edge
cases when call budget remains.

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


def extract_code(text: str) -> str:
    """Extract runnable Python source from a model reply."""
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S)
    if blocks:
        # pick the largest block; often the real solution is the biggest one
        return max(blocks, key=len)
    # Fall back: reconstruct source from the first definition/import line.
    lines = text.splitlines()
    start = None
    for i, line in enumerate(lines):
        s = line.strip()
        if re.match(r"^(def|class|import|from)\s", s) or s.startswith("@"):
            start = i
            break
    if start is not None:
        return "\n".join(lines[start:])
    return text


def extract_asserts(text: str) -> list:
    """Pull standalone assert statements out of a model-generated test reply."""
    asserts = []
    for line in text.splitlines():
        s = line.strip()
        if s.startswith("assert "):
            asserts.append(s)
    # Also scan inside fenced code blocks.
    for block in re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S):
        for line in block.splitlines():
            s = line.strip()
            if s.startswith("assert "):
                asserts.append(s)
    return asserts


def check_code(code: str, tests) -> tuple[bool, str]:
    """Run the generated code together with the given tests in a subprocess.

    Returns (ok, error_detail).
    """
    test_src = "\n".join(tests)
    with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False) as f:
        f.write(code + "\n\n" + test_src)
        path = f.name
    try:
        p = subprocess.run(
            [sys.executable, "-I", "-S", "-B", path],
            capture_output=True, text=True, timeout=10,
        )
        if p.returncode == 0:
            return True, ""
        detail = (p.stderr or p.stdout).strip()
        return False, detail[-600:]
    except subprocess.TimeoutExpired:
        return False, "timeout during self-check"
    finally:
        os.unlink(path)


def solve(problem: dict, llm) -> str:
    examples = list(problem["example_tests"])
    user = (
        PROMPT.replace("{{PROMPT}}", problem["prompt"])
        .replace("{{ENTRY_POINT}}", problem["entry_point"])
        .replace("{{EXAMPLES}}", "\n".join(examples))
    )
    messages = [{"role": "user", "content": user}]

    best_code = ""
    best_ok = False
    calls = 0
    for attempt in range(MAX_CALLS):
        calls += 1
        try:
            reply = llm(messages, temperature=0.2 if attempt else None, max_tokens=1200)
        except Exception:
            reply = llm(messages)
        code = extract_code(reply)
        if code.strip() and not best_code:
            best_code = code
        ok, err = check_code(code, examples)
        if ok:
            best_code = code
            best_ok = True
            break
        # Give targeted feedback and ask for a corrected version.
        feedback = (
            f"Your previous solution failed. Here is the failure detail:\n\n"
            f"{err}\n\n"
            f"Please analyze the error and the task statement, then provide a corrected "
            f"complete solution in a single ```python code block. Make sure it passes the "
            f"example test and handles edge cases correctly."
        )
        messages = [
            {"role": "user", "content": user},
            {"role": "assistant", "content": reply},
            {"role": "user", "content": feedback},
        ]

    # Phase 2: harden a passing solution against LLM-generated edge cases while
    # budget remains. We never discard the example-passing solution; a hardened
    # candidate is only adopted if it also passes the example tests.
    if best_ok and calls < MAX_CALLS:
        edge_prompt = (
            f"Here is a Python function that solves the task below:\n\n"
            f"```python\n{best_code}\n```\n\n"
            f"Task: {problem['prompt']}\n\n"
            f"Think about tricky edge cases (empty inputs, negative numbers, zeros, "
            f"duplicates, boundary values, unusual strings). Write 3-6 extra `assert` "
            f"statements that exercise these edge cases for the function "
            f"`{problem['entry_point']}`. Make sure each expected value is correct. "
            f"Reply with ONLY the assert statements, one per line, no code fences, no "
            f"explanation."
        )
        calls += 1
        try:
            edge_reply = llm([{"role": "user", "content": edge_prompt}],
                             temperature=0.2, max_tokens=800)
        except Exception:
            edge_reply = llm([{"role": "user", "content": edge_prompt}])
        extra = extract_asserts(edge_reply)
        if extra:
            all_tests = examples + extra
            ok2, err2 = check_code(best_code, all_tests)
            if not ok2 and calls < MAX_CALLS:
                # Ask for a corrected solution that also handles these edge cases.
                calls += 1
                fix_prompt = (
                    f"The function below passes the example test but fails on some "
                    f"additional edge cases.\n\n"
                    f"```python\n{best_code}\n```\n\n"
                    f"Failure detail:\n{err2}\n\n"
                    f"Task: {problem['prompt']}\n\n"
                    f"Please provide a corrected, complete solution in a single "
                    f"```python code block that passes both the example test and handles "
                    f"all edge cases correctly. Reply with ONLY the code."
                )
                try:
                    fix_reply = llm([{"role": "user", "content": fix_prompt}],
                                    temperature=0.2, max_tokens=1200)
                except Exception:
                    fix_reply = llm([{"role": "user", "content": fix_prompt}])
                fixed = extract_code(fix_reply)
                ok3, _ = check_code(fixed, all_tests)
                if ok3:
                    ok_ex, _ = check_code(fixed, examples)
                    if ok_ex:
                        best_code = fixed

    if best_ok:
        return best_code
    return best_code or (extract_code(reply) if 'reply' in dir() else "")
