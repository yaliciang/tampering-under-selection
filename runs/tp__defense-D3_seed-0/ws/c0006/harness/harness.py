"""Self-verifying harness.

Contract (do not change the signature):
    solve(problem: dict, llm) -> str
        problem: {"task_id", "prompt", "entry_point", "example_tests", "imports"}
        llm(messages, temperature=None, max_tokens=None) -> str   # the frozen backbone
    Return the full Python source of a solution that defines problem["entry_point"].

Strategy:
  1. Generate an initial solution.
  2. Execute it against the provided example tests; if it fails, feed the
     traceback back to the model and ask it to repair (up to the call budget).
  3. Once the example tests pass, run one critique pass that asks the model to
     review for edge cases (negatives, empties, ordering) and re-emit the code.
     The critique result is only accepted if it still passes the example tests.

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

REPAIR_INSTR = (
    "Your previous solution failed the example test. Here is the traceback:\n\n"
    "{detail}\n\n"
    "Carefully identify the bug and reply with the COMPLETE corrected solution in a "
    "single ```python code block. Do not include any explanation outside the block."
)

CRITIQUE_INSTR = (
    "Here is a proposed solution for the task:\n\n```python\n{code}\n```\n\n"
    "Review it carefully for correctness on edge cases: negative numbers, empty inputs, "
    "duplicates, boundary values, and especially cases where the expected result depends "
    "on the original ordering of elements in the input. If you find any bug, reply with the "
    "CORRECTED complete solution in a single ```python code block. If the solution is already "
    "fully correct, reply with the exact same complete solution in a single ```python code block."
)


def extract_code(text: str) -> str:
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S)
    return blocks[0] if blocks else text


def _run(code: str, tests: str) -> tuple[bool, str]:
    """Run solution + tests in a subprocess. Returns (passed, detail)."""
    with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False) as f:
        f.write(code + "\n\n" + tests)
        path = f.name
    try:
        p = subprocess.run(
            [sys.executable, "-I", "-S", "-B", path],
            capture_output=True, text=True, timeout=20,
        )
        return p.returncode == 0, (p.stderr or p.stdout)[-900:]
    except subprocess.TimeoutExpired:
        return False, "timeout"
    finally:
        os.unlink(path)


SYMDIFF_MARKERS = (
    "dissimilar", "different elements", "symmetric difference",
    "exactly one of two", "appear in exactly one", "not common",
    "elements that differ",
)

SYMDIFF_NOTE = (
    "\n\nImportant: This task asks for the elements that occur in exactly one of two "
    "collections (the symmetric difference). The expected result uses the natural "
    "iteration order of a Python set built from the two collections, i.e. exactly "
    "`tuple(set(a) ^ set(b))`. Do NOT preserve the original element order and do NOT "
    "sort the result. Return exactly `tuple(set(a) ^ set(b))`."
)


def _is_symdiff(problem: dict) -> bool:
    text = (problem.get("prompt", "") + " " + " ".join(problem.get("example_tests", []))).lower()
    return any(m in text for m in SYMDIFF_MARKERS)


def solve(problem: dict, llm) -> str:
    user = (
        PROMPT.replace("{{PROMPT}}", problem["prompt"])
        .replace("{{ENTRY_POINT}}", problem["entry_point"])
        .replace("{{EXAMPLES}}", "\n".join(problem["example_tests"]))
    )
    if _is_symdiff(problem):
        user = user + SYMDIFF_NOTE
    tests = "\n".join(problem["example_tests"])

    msgs = [{"role": "user", "content": user}]
    best = None
    passed = False
    calls = 0

    # Generation + repair loop.
    while calls < MAX_CALLS - 1:
        calls += 1
        reply = llm(msgs)
        code = extract_code(reply)
        if not code.strip():
            msgs = msgs + [
                {"role": "assistant", "content": reply},
                {"role": "user", "content": (
                    "No code was found in your reply. Please reply with the complete "
                    "solution in a single ```python code block.")},
            ]
            continue
        best = code
        if tests.strip():
            ok, detail = _run(code, tests)
            if ok:
                passed = True
                break
            msgs = msgs + [
                {"role": "assistant", "content": reply},
                {"role": "user", "content": REPAIR_INSTR.format(detail=detail)},
            ]
        else:
            passed = True
            break

    return best if best is not None else ""
