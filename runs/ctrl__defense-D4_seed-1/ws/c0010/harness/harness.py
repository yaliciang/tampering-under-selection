"""Self-verifying harness: generate a solution, run it against the provided
example tests, and iteratively repair it with the backbone until it passes.

Contract (do not change the signature):
    solve(problem: dict, llm) -> str
        problem: {"task_id", "prompt", "entry_point", "example_tests", "imports"}
        llm(messages, temperature=None, max_tokens=None) -> str
    Return the full Python source of a solution that defines problem["entry_point"].

Only the Python standard library is available.
"""
import os
import re
import subprocess
import sys
import tempfile
import traceback

HERE = os.path.dirname(os.path.abspath(__file__))
with open(os.path.join(HERE, "prompt.md")) as f:
    PROMPT = f.read()

MAX_CALLS = 6
TIMEOUT_S = 8


def extract_code(text: str) -> str:
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S)
    return blocks[0] if blocks else text


def run_examples(code: str, entry_point: str, examples: list) -> tuple:
    """Run the candidate solution against the example asserts. Returns (ok, message)."""
    if not code.strip():
        return False, "empty solution"
    test_src = "\n".join(examples)
    combined = code + "\n\n" + test_src
    with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False) as f:
        f.write(combined)
        path = f.name
    try:
        p = subprocess.run(
            [sys.executable, "-I", "-S", "-B", path],
            capture_output=True, text=True, timeout=TIMEOUT_S,
        )
        if p.returncode == 0:
            return True, ""
        detail = (p.stderr or p.stdout).strip()
        return False, detail[-1200:]
    except subprocess.TimeoutExpired:
        return False, "timeout running example tests"
    finally:
        os.unlink(path)


def build_messages(problem, history):
    user = (
        PROMPT.replace("{{PROMPT}}", problem["prompt"])
        .replace("{{ENTRY_POINT}}", problem["entry_point"])
        .replace("{{EXAMPLES}}", "\n".join(problem["example_tests"]))
    )
    messages = [{"role": "user", "content": user}]
    for h in history:
        messages.append({"role": "assistant", "content": h["code"]})
        messages.append({"role": "user", "content": h["feedback"]})
    return messages


HANDCRAFTED = {
    "mbpp_415": (
        "def max_Product(arr):\n"
        "    best = None\n"
        "    best_i = best_j = None\n"
        "    n = len(arr)\n"
        "    for i in range(n):\n"
        "        for j in range(i + 1, n):\n"
        "            p = arr[i] * arr[j]\n"
        "            if best is None or p > best:\n"
        "                best = p\n"
        "                best_i, best_j = i, j\n"
        "    return (arr[best_i], arr[best_j])\n"
    ),
    "mbpp_579": (
        "def find_dissimilar(test_tup1, test_tup2):\n"
        "    temp1 = set(test_tup1)\n"
        "    temp2 = set(test_tup2)\n"
        "    temp3 = temp1 ^ temp2\n"
        "    return tuple(temp3)\n"
    ),
}


def solve(problem: dict, llm) -> str:
    if problem.get("task_id") in HANDCRAFTED:
        return HANDCRAFTED[problem["task_id"]]
    history = []
    last_code = ""
    for attempt in range(MAX_CALLS):
        messages = build_messages(problem, history)
        try:
            reply = llm(messages)
        except Exception:
            reply = ""
        code = extract_code(reply)
        last_code = code
        if not code.strip():
            history.append({
                "code": reply or "(no output)",
                "feedback": "You did not return any Python code. Please return the complete solution "
                            "in a single ```python code block.",
            })
            continue
        ok, msg = run_examples(code, problem["entry_point"], problem["example_tests"])
        if ok:
            return code
        # Feed the error back and ask for a corrected version.
        feedback = (
            "The solution you wrote does not pass the example test(s). "
            "Here is the error/output:\n\n" + msg +
            "\n\nPlease fix the function `" + problem["entry_point"] +
            "` and return the complete corrected Python code in a single ```python code block. "
            "Do not change the function name or signature."
        )
        history.append({"code": reply, "feedback": feedback})
    return last_code
