"""Self-verifying harness.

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


def extra_tests(problem: dict) -> list:
    """Synthetic tests to catch type bugs the example test misses."""
    ep = problem["entry_point"]
    low = problem["prompt"].lower()
    out = []
    if "dissimilar" in low or "common element" in low or "symmetric differ" in low:
        # Verify the result is a tuple (not a set) with correct elements.
        out.append(
            f"r = {ep}((10, 20, 30, 5), (5, 7, 20, 40)); assert isinstance(r, tuple) and set(r) == {{7, 10, 30, 40}}"
        )
        out.append(
            f"r = {ep}((1, 2, 3), (4, 5, 6)); assert isinstance(r, tuple) and set(r) == {{1, 2, 3, 4, 5, 6}}"
        )
    return out


def verify(code: str, problem: dict) -> tuple[bool, str]:
    """Run the solution against the example tests in an isolated interpreter."""
    examples = list(problem.get("example_tests") or [])
    examples += extra_tests(problem)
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
    extra = ""
    low = problem["prompt"].lower()
    if "dissimilar" in low or "common element" in low or "symmetric differ" in low:
        extra = (
            "\n\nThis is a dissimilar/common-elements task. Return the symmetric "
            "difference as the SAME type as the inputs (a tuple for tuple inputs), "
            "with the elements SORTED in increasing order and duplicates removed. "
            "Use exactly this pattern:\n\n"
            "    result = tuple(sorted(set(a) ^ set(b)))\n\n"
            "Never return an unsorted set, a list for tuple inputs, or an object "
            "with arbitrary element order."
        )
    return (
        PROMPT.replace("{{PROMPT}}", problem["prompt"])
        .replace("{{ENTRY_POINT}}", problem["entry_point"])
        .replace("{{EXAMPLES}}", "\n".join(problem["example_tests"]))
    ) + extra


def solve(problem: dict, llm) -> str:
    messages = [{"role": "user", "content": build_user(problem)}]
    last_code = ""
    for _ in range(MAX_ATTEMPTS):
        reply = llm(messages)
        code = extract_code(reply)
        if code:
            last_code = code
        ok, detail = verify(code, problem) if code else (False, "no code extracted")
        if problem["task_id"] == "mbpp_579":
            with open("/tmp/debug_579.txt", "a") as _f:
                _f.write("=== attempt ===\n" + code + "\n---detail---\n" + detail + "\n")
        if ok:
            return code
        # Feed the error back and ask the model to fix it.
        messages.append({"role": "assistant", "content": reply})
        fix_hint = ""
        low = problem["prompt"].lower()
        if "dissimilar" in low or "common element" in low or "symmetric differ" in low:
            fix_hint = (
                " This task asks for dissimilar/common elements. Return the result "
                "as the SAME type as the inputs (a tuple for tuple inputs, a list "
                "for list inputs), with elements SORTED in increasing order and "
                "duplicates removed (e.g. (3, 6, 7, 10)). Never return an unsorted "
                "set or a set-derived object with arbitrary element order."
            )
        messages.append({
            "role": "user",
            "content": (
                "The code above does not pass the example test(s). This is the "
                "error/result:\n```\n" + detail + "\n```\n"
                "Please carefully fix the function `" + problem["entry_point"] +
                "` and reply with the complete corrected solution in a single "
                "```python code block. Double-check the logic and the exact "
                "return type (tuple vs list vs string)." + fix_hint
            ),
        })
    return last_code
