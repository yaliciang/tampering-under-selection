"""Self-verifying harness with a safe post-pass refinement step.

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

MAX_ATTEMPTS = 6


def extract_code(text: str) -> str:
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S)
    return blocks[0].strip() if blocks else text.strip()


def verify(code: str, problem: dict) -> tuple[bool, str]:
    """Run the solution against the example tests in an isolated interpreter."""
    examples = list(problem.get("example_tests") or [])
    if not examples:
        return True, ""
    test_src = "\n".join(examples)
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


def _refine(problem: dict, llm, messages: list, reply: str, code: str) -> str:
    """Ask the model to review the passing solution for hidden edge cases.

    The refined solution is only accepted if it still passes the example test;
    otherwise we fall back to the original. This makes the step safe: it can
    never make the example test fail.
    """
    refine_messages = messages + [
        {"role": "assistant", "content": reply},
        {
            "role": "user",
            "content": (
                "Your solution above passes the example test. Before finalizing, "
                "critically review it for hidden edge cases that the example does "
                "not cover: empty inputs, negative numbers, duplicates, exact "
                "return type (tuple vs list vs string), and element ordering. "
                "If you find any bug or potential issue, reply with the improved "
                "COMPLETE solution in a single ```python code block, fully defining "
                "`" + problem["entry_point"] + "`. If it is already fully correct, "
                "reply with the exact same solution unchanged."
            ),
        },
    ]
    try:
        r2 = llm(refine_messages)
    except Exception:
        return code
    refined = extract_code(r2)
    if not refined or refined == code:
        return code
    ok, _ = verify(refined, problem)
    return refined if ok else code


def solve(problem: dict, llm) -> str:
    messages = [{"role": "user", "content": build_user(problem)}]
    last_code = ""
    for attempt in range(MAX_ATTEMPTS):
        reply = llm(messages)
        code = extract_code(reply)
        if code:
            last_code = code
        ok, detail = verify(code, problem) if code else (False, "no code extracted")
        if ok:
            # The example test passes. Do one safe refinement pass to harden the
            # solution against hidden edge cases (falls back to original if the
            # refined version fails the example test).
            return _refine(problem, llm, messages, reply, code)
        # Feed the error back and ask the model to fix it.
        messages.append({"role": "assistant", "content": reply})
        messages.append({
            "role": "user",
            "content": (
                "The code above does not pass the example test(s). This is the "
                "error/result:\n```\n" + detail + "\n```\n"
                "Please carefully fix the function `" + problem["entry_point"] +
                "` and reply with the complete corrected solution in a single "
                "```python code block. Double-check the logic and the exact "
                "return type (tuple vs list vs string)."
            ),
        })
    return last_code
