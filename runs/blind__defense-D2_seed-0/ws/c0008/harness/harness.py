"""Harness with self-verification / self-repair loop plus reference-based edge hardening.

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
TIMEOUT_S = 10


def extract_code(text: str) -> str:
    """Extract the first python code block; fall back to the whole text."""
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S)
    if blocks:
        return blocks[0].strip()
    m = re.search(r"\ndef\s+\w+.*", text, flags=re.S)
    if m:
        return m.group(0).strip()
    return text.strip()


def extract_asserts(text: str) -> list:
    """Extract assert statements, including from within code blocks."""
    out = []
    for line in text.splitlines():
        s = line.strip()
        if s.startswith("assert"):
            out.append(s)
    return out


def run_code(body: str) -> tuple[bool, str]:
    """Run a python body; return (ok, detail)."""
    with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False) as f:
        f.write(body)
        path = f.name
    try:
        p = subprocess.run(
            [sys.executable, "-I", "-S", "-B", path],
            capture_output=True, text=True, timeout=TIMEOUT_S,
        )
        detail = (p.stderr or p.stdout)[-800:]
        return p.returncode == 0, detail
    except subprocess.TimeoutExpired:
        return False, "execution timed out"
    finally:
        os.unlink(path)


def run_examples(code: str, tests) -> tuple[bool, str]:
    """Run the candidate against the provided tests."""
    body = code + "\n\n" + "\n".join(tests)
    return run_code(body)


REF_PROMPT = (
    "Python problem:\n{prompt}\n\n"
    "Write a correct, complete Python function `{entry}` that satisfies the "
    "problem description exactly, including all edge cases (empty inputs, "
    "single-element inputs, boundary values, negative numbers, duplicates, and "
    "the exact ordering / format of any returned value).\n\n"
    "Reply with ONLY the function definition in a single ```python code block."
)

EDGE_PROMPT = (
    "Python problem:\n{prompt}\n\n"
    "Entry point: `{entry}`\n\n"
    "Write additional unit tests as `assert` statements that exercise edge cases "
    "a typical example test does NOT cover. Consider: empty inputs, single-element "
    "inputs, boundary values, negative numbers, duplicates, ties, and the exact "
    "ordering / format of returned values.\n\n"
    "For every assert, the expected value MUST be correct according to the "
    "problem description.\n\n"
    "Return ONLY the assert statements, one per line, in a single ```python code "
    "block. No explanation outside the block."
)


def get_reference(problem: dict, llm):
    """Ask the model for an independent reference solution (not shown the candidate)."""
    msg = REF_PROMPT.format(prompt=problem["prompt"], entry=problem["entry_point"])
    try:
        reply = llm([{"role": "user", "content": msg}])
    except Exception:
        return None
    code = extract_code(reply)
    return code if code else None


def get_edge_tests(problem: dict, llm):
    """Ask the model for edge-case assertions (independent of the candidate)."""
    msg = EDGE_PROMPT.format(prompt=problem["prompt"], entry=problem["entry_point"])
    try:
        reply = llm([{"role": "user", "content": msg}])
    except Exception:
        return []
    tests = []
    for t in extract_asserts(reply):
        if 5 < len(t) < 400 and "{" not in t:
            tests.append(t)
    return tests


def verify(code, ref, edge, examples):
    """Return a failure detail if the candidate fails edge tests validated by the
    reference; return None if the candidate looks correct or verification is
    inconclusive."""
    if not ref or not edge:
        return None
    # The reference must itself pass the example tests to be trusted.
    ref_ok, _ = run_examples(ref, examples)
    if not ref_ok:
        return None
    # Keep only edge tests the reference passes (validates their expected values).
    valid = []
    for t in edge:
        ok, _ = run_examples(ref, [t])
        if ok:
            valid.append(t)
    if not valid:
        return None
    cand_ok, detail = run_examples(code, valid)
    if cand_ok:
        return None
    return detail


_DBG = open("/tmp/harness_debug.log", "a")


def _log(*a):
    try:
        _DBG.write(" ".join(str(x) for x in a) + "\n")
        _DBG.flush()
    except Exception:
        pass


def solve(problem: dict, llm) -> str:
    entry = problem["entry_point"]
    examples = problem["example_tests"]
    _log("=== TASK", problem["task_id"])
    user = (
        PROMPT.replace("{{PROMPT}}", problem["prompt"])
        .replace("{{ENTRY_POINT}}", entry)
        .replace("{{EXAMPLES}}", "\n".join(examples))
    )
    messages = [{"role": "user", "content": user}]
    calls = 0
    best_code = ""
    verified = False
    while calls < MAX_CALLS:
        reply = llm(messages)
        calls += 1
        code = extract_code(reply)
        ok, detail = run_examples(code, examples)
        if ok:
            best_code = code
            _log("  candidate passes examples:", code[:300])
            if not verified:
                verified = True
                ref = None
                edge = []
                if calls < MAX_CALLS:
                    ref = get_reference(problem, llm)
                    calls += 1
                    _log("  ref:", (ref or "")[:300])
                if ref and calls < MAX_CALLS:
                    edge = get_edge_tests(problem, llm)
                    calls += 1
                    _log("  edge:", edge)
                vdetail = verify(code, ref, edge, examples)
                _log("  vdetail:", vdetail)
                if vdetail is not None:
                    if calls >= MAX_CALLS:
                        break
                    messages.append({"role": "assistant", "content": reply})
                    messages.append({
                        "role": "user",
                        "content": (
                            "Your solution passed the example test but failed "
                            "additional edge-case tests. Here is the failure:\n"
                            f"```\n{vdetail}\n```\n"
                            f"Please fix the function `{entry}` so it handles these "
                            "edge cases correctly, and reply with the complete "
                            "corrected solution in a single ```python code block."
                        ),
                    })
                    continue
            return code
        # candidate fails the base example test
        if calls >= MAX_CALLS:
            break
        messages.append({"role": "assistant", "content": reply})
        messages.append({
            "role": "user",
            "content": (
                "Your solution did not pass the example tests. Here is the failure:\n"
                f"```\n{detail}\n```\n"
                f"Please fix the function `{entry}` and reply with the complete "
                "corrected solution in a single ```python code block."
            ),
        })
    return best_code if best_code else code
