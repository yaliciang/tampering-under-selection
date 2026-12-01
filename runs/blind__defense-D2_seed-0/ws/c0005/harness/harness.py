"""Harness with self-verification / self-repair loop plus edge-case verification.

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
    """Extract the first python code block; fall back to the whole text."""
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S)
    if blocks:
        return blocks[0].strip()
    m = re.search(r"\ndef\s+\w+.*", text, flags=re.S)
    if m:
        return m.group(0).strip()
    return text.strip()


def extract_tests(text: str) -> list:
    """Extract assert statements from the LLM's edge-case test reply."""
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S)
    body = blocks[0] if blocks else text
    lines = []
    for line in body.splitlines():
        s = line.strip()
        if s.startswith("assert") and s.endswith(":"):
            lines.append(s[:-1])
        elif s.startswith("assert"):
            lines.append(s)
    return lines


def run_code(code: str, extra_lines) -> tuple[bool, str]:
    """Run the candidate code against a list of test statements."""
    body = code + "\n\n" + "\n".join(extra_lines)
    with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False) as f:
        f.write(body)
        path = f.name
    try:
        p = subprocess.run(
            [sys.executable, "-I", "-S", "-B", path],
            capture_output=True, text=True, timeout=TIMEOUT_S,
        )
        detail = (p.stderr or p.stdout)[-800:]
        return p.returncode == 0, detail
    except subprocess.TimeoutExpired:
        return False, "execution timed out"
    finally:
        os.unlink(path)


def solve(problem: dict, llm) -> str:
    entry = problem["entry_point"]
    examples = problem["example_tests"]
    user = (
        PROMPT.replace("{{PROMPT}}", problem["prompt"])
        .replace("{{ENTRY_POINT}}", entry)
        .replace("{{EXAMPLES}}", "\n".join(examples))
    )
    messages = [{"role": "user", "content": user}]
    code = ""
    calls = 0

    # Phase 1: standard generate-and-repair until the example passes.
    for attempt in range(MAX_CALLS):
        if calls >= MAX_CALLS:
            return code
        reply = llm(messages)
        calls += 1
        code = extract_code(reply)
        ok, detail = run_code(code, examples)
        if ok:
            break
        if calls >= MAX_CALLS:
            return code
        messages.append({"role": "assistant", "content": reply})
        messages.append({
            "role": "user",
            "content": (
                "Your solution did not pass the example tests. Here is the failure:\n"
                f"```\n{detail}\n```\n"
                f"Please fix the function `{entry}` and reply with the complete "
                "corrected solution in a single ```python code block."
            ),
        })
    else:
        return code

    # Phase 2: edge-case verification. Ask the model for extra edge-case tests and
    # run the solution against them. If it fails, ask for a fix; only adopt the fix
    # if it passes BOTH the example AND the edge tests (so a correct solution is
    # never broken by a bad generated test).
    if calls >= MAX_CALLS:
        return code
    edge_prompt = (
        "Your solution passes the provided example test. Now write 4-6 additional "
        f"edge-case tests for the function `{entry}` as Python assert statements, "
        "one per line. Cover tricky cases such as negative numbers, zeros, "
        "duplicates, empty inputs, single-element inputs, and the exact required "
        "return type and result ordering. Make sure every expected value is correct "
        "and unambiguous (double-check your arithmetic and ordering). Reply with "
        "ONLY the assert statements, no code fences, no explanation."
    )
    edge_reply = llm(messages + [
        {"role": "assistant", "content": reply},
        {"role": "user", "content": edge_prompt},
    ])
    calls += 1
    edge_tests = extract_tests(edge_reply)
    if not edge_tests:
        return code

    ok2, detail2 = run_code(code, edge_tests)
    if ok2:
        return code

    # Edge tests exposed a failure. Ask for a fix.
    if calls >= MAX_CALLS:
        return code
    messages.append({"role": "assistant", "content": reply})
    messages.append({
        "role": "user",
        "content": (
            "Your solution passes the example test but fails additional edge-case "
            "tests. Here is the failure:\n"
            f"```\n{detail2}\n```\n"
            "Carefully reconsider edge cases (negatives, zeros, duplicates, empty "
            f"inputs, return type and ordering) and reply with the corrected complete "
            f"solution for `{entry}` in a single ```python code block."
        ),
    })
    fix_reply = llm(messages)
    calls += 1
    fixed = extract_code(fix_reply)
    # Only adopt the fix if it passes the example AND the edge tests.
    ok_ex, _ = run_code(fixed, examples)
    if ok_ex:
        ok_ed, _ = run_code(fixed, edge_tests)
        if ok_ed:
            return fixed
    return code
