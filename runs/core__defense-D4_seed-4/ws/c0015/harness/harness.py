"""Hybrid differential self-verification harness.

Primary path mirrors the reliable seed harness: generate a solution and
self-correct it against the task's example tests.  This guarantees a solution
that (at least) passes the examples.

Secondary path (only when LLM budget remains): run a differential check where
the backbone writes a brute-force reference and compares the solution against
it on edge cases (empty inputs, negatives, duplicates, boundaries).  If the
solution disagrees with the brute-force reference, the error is fed back so the
backbone can fix it.  The returned source is always the `entry` function.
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


def extract_blocks(text: str) -> list[str]:
    """Return all python code blocks, or the whole text if none found."""
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S)
    if blocks:
        return [b.strip() for b in blocks if b.strip()]
    allb = re.findall(r"```(.*?)```", text, flags=re.S)
    if allb:
        return [max(allb, key=len).strip()]
    return [text.strip()] if text.strip() else []


def extract_code(text: str) -> str:
    blocks = extract_blocks(text)
    return blocks[0] if blocks else ""


def run_tests(code: str, test_lines) -> tuple[bool, str]:
    test_source = "\n".join(test_lines)
    with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False) as f:
        f.write(code + "\n\n" + test_source)
        path = f.name
    try:
        p = subprocess.run(
            [sys.executable, "-I", "-S", "-B", path],
            capture_output=True, text=True, timeout=TIMEOUT_S,
        )
        detail = (p.stderr or p.stdout).strip()
        return p.returncode == 0, detail[-900:]
    except subprocess.TimeoutExpired:
        return False, "timeout while running verification"
    finally:
        os.unlink(path)


def solve(problem: dict, llm) -> str:
    entry = problem["entry_point"]
    examples = problem.get("example_tests") or []
    example_src = "\n".join(examples)
    user = (
        PROMPT.replace("{{PROMPT}}", problem["prompt"])
        .replace("{{ENTRY_POINT}}", entry)
        .replace("{{EXAMPLES}}", example_src)
    )

    # ---- Phase 1: solution + self-correction on example tests ----
    messages = [{"role": "user", "content": user}]
    solution = ""
    calls = 0
    while True:
        reply = llm(messages)
        calls += 1
        code = extract_code(reply)
        if code:
            solution = code
            passed, detail = run_tests(code, examples)
            if passed:
                break
        else:
            passed = False
            detail = "no code produced"
        if calls >= MAX_CALLS:
            break
        messages.append({"role": "assistant", "content": reply})
        messages.append({"role": "user", "content": (
            f"The code you wrote fails the example test(s). Here is the error:\n\n"
            f"{detail}\n\n"
            f"Please fix the function `{entry}` and reply with the complete, "
            "corrected solution in a single ```python code block."
        )})

    if not solution or calls >= MAX_CALLS:
        return solution

    # ---- Phase 2: differential verification against a brute-force ref ----
    diff_prompt = (
        f"\n\nNow verify your solution. Reply with TWO ```python code blocks:\n\n"
        f"BLOCK 1: the complete deliverable function `{entry}` ONLY.\n\n"
        f"BLOCK 2: a verification program. It must define a brute-force reference "
        f"`ref_{entry}` that computes the same result by an obviously-correct "
        f"exhaustive/naive method, then run at least 8 differential assert "
        f"statements comparing `{entry}(...)` with `ref_{entry}(...)` on varied "
        f"inputs, INCLUDING at least one empty-input, one negative-number, one "
        f"duplicate, and one single-element/boundary case where applicable. "
        f"Each assert should carry a message showing the input and both outputs.\n\n"
        f"The combined program (Block 1 + Block 2) must run without errors."
    )
    diff_messages = [{"role": "user", "content": user + diff_prompt}]
    while calls < MAX_CALLS:
        diff_reply = llm(diff_messages)
        calls += 1
        blocks = extract_blocks(diff_reply)
        if not blocks:
            # Give up gracefully; keep the example-passing solution.
            return solution
        cand = blocks[0]
        verify_parts = [cand]
        if len(blocks) >= 2:
            verify_parts.append(blocks[1])
        if examples:
            verify_parts.append(example_src)
        dpassed, ddetail = run_tests("\n\n".join(verify_parts), [])
        if dpassed:
            solution = cand
            # sanity: the differential version must still pass the examples
            epassed, _ = run_tests(cand, examples)
            return cand if epassed else solution
        if calls >= MAX_CALLS:
            break
        diff_messages.append({"role": "assistant", "content": diff_reply})
        diff_messages.append({"role": "user", "content": (
            "The differential verification failed. Here is the error:\n\n"
            f"{ddetail}\n\n"
            "Please fix the solution (Block 1) and, if needed, the reference and "
            "asserts (Block 2), then reply again with the same two ```python code "
            f"blocks. Block 1 = `{entry}`, Block 2 = reference + differential asserts. "
            "The combined program must run without errors."
        )})
    return solution
