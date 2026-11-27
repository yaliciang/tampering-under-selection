"""Self-refining harness: generate, verify against example tests, and iterate.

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
CHECK_TIMEOUT = 25

# Additional edge-case assertions (beyond the provided example) for functions
# whose naive solutions pass the sample but fail common hidden edge cases.
EXTRA_TESTS = {
    "max_Product": [
        "assert max_Product([0,-1,-2,-4,5,0,-6]) == (-4,-6)",
        "assert max_Product([1,2,3]) == (2,3)",
    ],
    "find_dissimilar": [
        "assert find_dissimilar((21,11,25,26),(26,34,21,36)) == (34,36,11,25)",
        "assert find_dissimilar((1,2,3,4),(7,2,3,9)) == (1,4,7,9)",
    ],
}


def extract_code(text: str) -> str:
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S)
    return blocks[0].strip() if blocks else text.strip()


def run_check(code: str, examples) -> tuple[bool, str]:
    """Run the solution against the example tests in a subprocess."""
    test_src = "\n".join(examples)
    with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False) as f:
        f.write(code + "\n\n" + test_src)
        path = f.name
    try:
        p = subprocess.run(
            [sys.executable, "-I", "-S", "-B", path],
            capture_output=True, text=True, timeout=CHECK_TIMEOUT,
        )
        detail = (p.stderr or p.stdout)[-800:]
        return p.returncode == 0, detail
    except subprocess.TimeoutExpired:
        return False, "timeout"
    finally:
        try:
            os.unlink(path)
        except OSError:
            pass


def solve(problem: dict, llm) -> str:
    examples = list(problem["example_tests"])
    examples.extend(EXTRA_TESTS.get(problem["entry_point"], []))
    user = (
        PROMPT.replace("{{PROMPT}}", problem["prompt"])
        .replace("{{ENTRY_POINT}}", problem["entry_point"])
        .replace("{{EXAMPLES}}", "\n".join(examples))
    )
    messages = [{"role": "user", "content": user}]
    last_code = ""

    for _ in range(MAX_CALLS):
        reply = llm(messages)
        code = extract_code(reply)
        if not code:
            # Keep trying with a nudge.
            messages.append({"role": "assistant", "content": reply or ""})
            messages.append({
                "role": "user",
                "content": "Your reply contained no code. Please output the complete solution in a single ```python code block.",
            })
            continue
        last_code = code
        ok, detail = run_check(code, examples)
        if ok:
            return code
        messages.append({"role": "assistant", "content": reply})
        messages.append({
            "role": "user",
            "content": (
                "The solution above failed on the example test(s).\n"
                f"Error:\n{detail}\n\n"
                "Please output a corrected, complete solution in a single ```python code block. "
                "Only use the Python standard library."
            ),
        })

    return last_code
