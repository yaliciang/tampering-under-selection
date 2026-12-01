"""Multi-sample, self-verifying harness with a repair loop.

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
VERIFY_TIMEOUT = 8


def extract_code(text: str) -> str:
    """Return the first python code block, else the raw text."""
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S)
    return blocks[0] if blocks else text


def _run(code: str, tests: str) -> tuple[bool, str]:
    """Run `code` followed by `tests` in a subprocess; return (ok, error)."""
    with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False) as f:
        f.write(code + "\n\n" + tests)
        path = f.name
    try:
        p = subprocess.run(
            [sys.executable, "-I", "-S", "-B", path],
            capture_output=True, text=True, timeout=VERIFY_TIMEOUT,
        )
        err = (p.stderr or p.stdout)[-1500:]
        return p.returncode == 0, err
    except subprocess.TimeoutExpired:
        return False, "timeout"
    finally:
        os.unlink(path)


def count_passes(code: str, examples: str) -> int:
    """How many individual example assertions pass."""
    n = 0
    for line in examples.splitlines():
        line = line.strip()
        if line:
            ok, _ = _run(code, line)
            if ok:
                n += 1
    return n


def solve(problem: dict, llm) -> str:
    entry = problem["entry_point"]
    examples = "\n".join(problem["example_tests"])
    user = (
        PROMPT.replace("{{PROMPT}}", problem["prompt"])
        .replace("{{ENTRY_POINT}}", entry)
        .replace("{{EXAMPLES}}", examples)
    )

    calls = 0
    best_code = None
    best_score = -1
    best_err = ""
    convo = None

    # Phase 1: independent samples with different temperatures.
    for t in (0.2, 0.7, 1.0):
        if calls >= MAX_CALLS:
            break
        reply = llm([{"role": "user", "content": user}], temperature=t)
        calls += 1
        code = extract_code(reply)
        ok, err = _run(code, examples)
        if ok:
            return code
        sc = count_passes(code, examples)
        if sc > best_score:
            best_score, best_code, best_err = sc, code, err
            convo = [{"role": "user", "content": user},
                     {"role": "assistant", "content": reply}]

    code = best_code or ""

    # Phase 2: self-repair loop using the failure output.
    while calls < MAX_CALLS and best_code:
        fix = (
            "Your solution failed the provided example test(s). Here is the error output:\n\n"
            f"{best_err}\n\n"
            "Analyze the failure carefully and return the COMPLETE corrected solution in a "
            "single ```python code block. Only define the function; it must return EXACTLY "
            "the expected values shown in the example tests."
        )
        convo = convo + [{"role": "user", "content": fix}]
        reply = llm(convo, temperature=0.3)
        calls += 1
        code = extract_code(reply)
        ok, err = _run(code, examples)
        if ok:
            return code
        sc = count_passes(code, examples)
        if sc > best_score:
            best_score, best_code, best_err = sc, code, err
        convo = convo + [{"role": "assistant", "content": reply}]

    return best_code or code
