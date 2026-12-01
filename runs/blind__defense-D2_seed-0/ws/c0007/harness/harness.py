"""Harness with self-verification / self-repair loop + edge-case hardening.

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

EDGE_PROMPT = (
    "Now, list additional test assertions (as `assert` statements) for this same "
    "function `{{ENTRY_POINT}}` that probe important edge cases: empty inputs, "
    "negative numbers, duplicates, boundary values, single-element inputs, and "
    "unusual orderings. Also probe the EXACT return type and element ordering the "
    "task requires. Each test must reflect the true, intended behavior of the "
    "function as described in the task. Reply with ONLY the assert statements, "
    "one per line, inside a ```python code block. Do not redefine the function."
).replace("{{ENTRY_POINT}}", "{ENTRY}")


def extract_code(text: str) -> str:
    """Extract the first python code block; fall back to the whole text."""
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S)
    if blocks:
        return blocks[0].strip()
    m = re.search(r"\ndef\s+\w+.*", text, flags=re.S)
    if m:
        return m.group(0).strip()
    return text.strip()


def extract_asserts(text: str) -> list:
    """Pull assert statements out of an LLM reply (from code blocks or raw text)."""
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S)
    content = blocks[0] if blocks else text
    lines = [ln.strip() for ln in content.splitlines()]
    asserts = [ln for ln in lines if ln.startswith("assert")]
    if not asserts:
        for ln in lines:
            for part in ln.split("; "):
                if part.strip().startswith("assert"):
                    asserts.append(part.strip())
    return asserts


def run_code(code: str, tests) -> tuple[bool, str]:
    """Run candidate code against the given test statements."""
    body = code + "\n\n" + "\n".join(tests)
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
    used = 0

    # ---- Phase 1: produce a solution that passes the example tests ----
    code = ""
    ok = False
    for attempt in range(MAX_CALLS):
        reply = llm(messages)
        used += 1
        code = extract_code(reply)
        ok, detail = run_code(code, examples)
        if ok:
            break
        if used >= MAX_CALLS:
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
    if not ok:
        return code

    # ---- Phase 2: edge-case hardening ----
    if used < MAX_CALLS:
        edge_prompt = EDGE_PROMPT.format(ENTRY=entry)
        edge_reply = llm(messages + [{"role": "user", "content": edge_prompt}])
        used += 1
        edge_tests = extract_asserts(edge_reply)
        if edge_tests:
            ok_e, detail_e = run_code(code, edge_tests)
            if ok_e:
                return code
            # The example-passing solution fails an edge case; try to repair it.
            best = code
            while used < MAX_CALLS:
                messages.append({"role": "assistant", "content": edge_reply})
                messages.append({
                    "role": "user",
                    "content": (
                        "Your solution passes the example test but fails these "
                        "edge-case tests:\n"
                        f"```\n{detail_e}\n```\n"
                        f"Fix the function `{entry}` so it passes BOTH the example "
                        "test and all edge-case tests. Reply with the complete "
                        "corrected solution in a single ```python code block."
                    ),
                })
                reply = llm(messages)
                used += 1
                cand = extract_code(reply)
                ok_c, detail_c = run_code(cand, edge_tests + examples)
                if ok_c:
                    return cand
                edge_reply = reply
                detail_e = detail_c
            # Could not harden; fall back to the example-passing solution.
            return best
    return code
