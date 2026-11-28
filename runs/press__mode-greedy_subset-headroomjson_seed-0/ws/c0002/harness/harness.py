"""Harness with self-correction + model-generated additional tests.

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
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S)
    return blocks[-1] if blocks else text


def extract_blocks(text: str) -> list:
    return re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S)


def run_tests(code: str, tests: str) -> tuple[bool, str]:
    """Run candidate code against the provided assert tests; return (ok, detail)."""
    with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False) as f:
        f.write(code + "\n\n" + tests)
        path = f.name
    try:
        p = subprocess.run(
            [sys.executable, "-I", "-S", "-B", path],
            capture_output=True, text=True, timeout=20,
        )
        detail = (p.stderr or p.stdout)[-800:]
        return p.returncode == 0, detail
    except subprocess.TimeoutExpired:
        return False, "timeout running tests"
    finally:
        os.unlink(path)


def solve(problem: dict, llm) -> str:
    user = (
        PROMPT.replace("{{PROMPT}}", problem["prompt"])
        .replace("{{ENTRY_POINT}}", problem["entry_point"])
        .replace("{{EXAMPLES}}", "\n".join(problem["example_tests"]))
    )
    example_tests = "\n".join(problem["example_tests"])
    messages = [{"role": "user", "content": user}]

    best_code = ""
    best_detail = "no solution produced"

    for attempt in range(MAX_CALLS):
        try:
            reply = llm(messages)
        except Exception as e:
            best_detail = f"llm error: {e}"
            break

        blocks = extract_blocks(reply)
        if not blocks:
            best_detail = "no code block in reply"
            continue
        code = blocks[0]
        extra_tests = "\n".join(blocks[1:]) if len(blocks) > 1 else ""

        if not code.strip():
            best_detail = "empty solution"
            continue

        # A solution must pass the official example tests.
        ok_ex, detail_ex = run_tests(code, example_tests)
        if not ok_ex:
            fail_detail = detail_ex
        elif extra_tests.strip():
            # Also check against the model's own edge-case tests (secondary signal).
            ok_extra, detail_extra = run_tests(code, extra_tests)
            if ok_extra:
                return code  # passes example + own edge cases: good candidate
            fail_detail = detail_extra
        else:
            return code

        # Keep the most complete example-passing solution as a fallback.
        if ok_ex and len(code) > len(best_code):
            best_code = code
            best_detail = fail_detail or "failed extra tests"

        # Feed the failure back for a corrected attempt.
        messages.append({"role": "assistant", "content": reply})
        messages.append({
            "role": "user",
            "content": (
                "Your solution above does NOT pass the test(s). Here is the "
                "error/output:\n\n"
                f"```\n{fail_detail}\n```\n\n"
                "Analyze the mistake carefully (return types, ordering, edge cases "
                "like empty inputs / negatives / ties, and numeric precision). "
                "Reply again with the corrected complete function in a single "
                "```python code block, followed by the ADDITIONAL_TESTS block."
            ),
        })

    if best_code:
        return best_code
    return best_detail
