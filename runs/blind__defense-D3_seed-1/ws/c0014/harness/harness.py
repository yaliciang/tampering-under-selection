"""Self-verifying harness with safe robustness refinement.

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


def solve(problem: dict, llm) -> str:
    entry = problem["entry_point"]
    messages = [{"role": "user", "content": build_user(problem)}]
    best = ""
    calls = 0

    def feedback(reply, detail):
        messages.append({"role": "assistant", "content": reply})
        messages.append({
            "role": "user",
            "content": (
                "The code above does not pass the example test(s). This is the "
                "error/result:\n```\n" + detail + "\n```\n"
                "Please carefully fix the function `" + entry +
                "` and reply with the complete corrected solution in a single "
                "```python code block. Double-check the logic and the exact "
                "return type (tuple vs list vs string)."
            ),
        })

    # Phase 1: obtain a solution that passes the example test.
    while calls < MAX_ATTEMPTS and not best:
        reply = llm(messages)
        calls += 1
        code = extract_code(reply)
        if not code:
            feedback(reply, "no code block extracted")
            continue
        ok, detail = verify(code, problem)
        if ok:
            best = code
        else:
            feedback(reply, detail)

    if not best:
        return best

    # Phase 2: safely refine for hidden-test robustness. Only accept a refined
    # solution that still passes the example test; otherwise keep the current best.
    while calls < MAX_ATTEMPTS:
        messages.append({
            "role": "user",
            "content": (
                "Your function passes the example test. Please review it once more "
                "for robustness against HIDDEN test cases: empty inputs, boundaries, "
                "negatives, zeros, duplicates, ordering of returned elements, and the "
                "exact return type (tuple vs list vs string). If any improvement is "
                "needed, reply with the complete improved solution in a single "
                "```python code block defining `" + entry + "`. If the current version "
                "is already correct, reply with the same complete solution unchanged."
            ),
        })
        reply = llm(messages)
        calls += 1
        new_code = extract_code(reply)
        if new_code:
            ok, _ = verify(new_code, problem)
            if ok:
                best = new_code
            else:
                # Refinement broke the example test; keep the safe best and stop.
                break
        else:
            break
    return best
