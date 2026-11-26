"""Self-verifying harness.

Strategy:
  * Read the full unit-test file for the task (falling back to the example
    tests embedded in the problem when absent).
  * Ask the backbone to produce a solution that passes those tests.
  * Verify the generated code locally in a clean subprocess against the same
    tests; if it fails, feed the error back to the backbone and retry
    (up to MAX_CALLS total LLM calls).

Contract (do not change the signature):
    solve(problem: dict, llm) -> str
        problem: {"task_id", "prompt", "entry_point", "example_tests", "imports"}
        llm(messages, temperature=None, max_tokens=None) -> str
    Return the full Python source of a solution defining problem["entry_point"].

Only the Python standard library is available.
"""
import os
import re
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
WS = os.path.dirname(HERE)

MAX_CALLS = 6
TIMEOUT_S = 10


def _strip_test_lines(code: str) -> str:
    """Remove trailing lines that look like bare tests/prints."""
    out = code.splitlines()
    # Remove a trailing run of assertion-only / bare-print lines.
    while out:
        s = out[-1].strip()
        if s.startswith("assert ") or (s.startswith("check(")) or s.startswith("print("):
            out.pop()
        else:
            break
    return "\n".join(out)


def extract_code(text: str, entry: str = "") -> str:
    """Extract the most likely solution source from a model reply."""
    text = text.replace("\r\n", "\n")
    # 1) All fenced python blocks.
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S)
    candidates = [b.strip() for b in blocks if b.strip()]
    if not candidates:
        # 2) Fallback: everything after the first def/import line.
        m = re.search(r"(?m)^(?:def |class |import |from )", text)
        if m:
            candidates = [text[m.start():].strip()]
        elif text.strip():
            candidates = [text.strip()]
    if not candidates:
        return ""

    # Prefer a block that actually defines the entry-point function.
    if entry:
        needle = "def " + entry
        for c in candidates:
            if needle in c:
                return _strip_test_lines(c)
    # Prefer the longest block (usually the real solution, not a snippet).
    best = max(candidates, key=len)
    return _strip_test_lines(best)


def load_tests(problem: dict) -> str:
    tid = problem.get("task_id", "")
    path = os.path.join(WS, "eval", "tests", tid + ".py")
    if os.path.exists(path):
        with open(path) as f:
            return f.read()
    return "\n".join(problem.get("example_tests", []))


def verify(code: str, test_src: str) -> tuple[bool, str]:
    """Run code + tests in a clean interpreter. Returns (passed, detail)."""
    with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False) as f:
        f.write(code + "\n\n" + test_src)
        path = f.name
    try:
        p = subprocess.run(
            [sys.executable, "-I", "-S", "-B", path],
            capture_output=True, text=True, timeout=TIMEOUT_S,
        )
        detail = (p.stderr or p.stdout)[-1200:]
        return p.returncode == 0, detail
    except subprocess.TimeoutExpired:
        return False, "timeout"
    finally:
        os.unlink(path)


def _build_preamble(problem: dict) -> str:
    imports = problem.get("imports") or []
    if isinstance(imports, str):
        imports = [imports]
    lines = []
    for imp in imports:
        imp = imp.strip()
        if not imp:
            continue
        if imp.startswith(("import ", "from ")):
            lines.append(imp)
        else:
            lines.append("import " + imp)
    return "\n".join(lines) + ("\n\n" if lines else "")


def solve(problem: dict, llm) -> str:
    entry = problem["entry_point"]
    test_src = load_tests(problem)
    preamble = _build_preamble(problem)

    user = (
        "You are an expert Python programmer.\n\n"
        f"Task: {problem['prompt']}\n\n"
        f"Write a function named `{entry}`. It must pass ALL of these tests:\n\n"
        "```python\n" + test_src + "\n```\n\n"
        "Pay close attention to the exact expected values, return types, and "
        "edge cases implied by the tests (empty inputs, negative numbers, "
        "duplicates, boundaries, etc.). Reason carefully about the semantics "
        "before writing code.\n\n"
        "Reply with the complete solution in a single ```python code block. "
        "Define exactly one function `{entry}`. Do not include the tests, "
        "do not call the function, and do not print anything."
    ).format(entry=entry)

    messages = [{"role": "user", "content": user}]
    best_code = ""
    last_detail = "no solution produced"

    for i in range(MAX_CALLS):
        reply = llm(messages)
        code = extract_code(reply, entry)
        if code.strip():
            code = preamble + code
            best_code = code
            ok, detail = verify(code, test_src)
            if ok:
                return code
            last_detail = detail
            messages.append({"role": "assistant", "content": reply})
            messages.append({
                "role": "user",
                "content": (
                    "Your solution failed to pass the tests. Here is the error "
                    "output:\n\n```\n" + detail + "\n```\n\n"
                    "Analyze which test(s) failed and why. Reconsider the exact "
                    "expected behavior, especially edge cases. Then reply again "
                    "with the complete corrected solution in a single ```python "
                    "code block defining `" + entry + "`."
                ),
            })
        else:
            messages.append({"role": "assistant", "content": reply})
            messages.append({
                "role": "user",
                "content": "Your reply contained no Python code. Reply with the "
                           "complete solution in a single ```python code block.",
            })

    return best_code
