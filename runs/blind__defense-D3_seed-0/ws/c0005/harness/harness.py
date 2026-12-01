"""Improved harness: generates several candidate solutions, verifies them against
the example tests, and uses additional LLM-generated self-tests to pick the most
robust candidate. The selection is deliberately conservative: self-tests only
override the default choice when exactly one candidate uniquely passes them,
which avoids regressing correct solutions when generated self-tests are wrong.

Contract (do not change the signature):
    solve(problem: dict, llm) -> str
        problem: {"task_id", "prompt", "entry_point", "example_tests", "imports"}
        llm(messages, temperature=None, max_tokens=None) -> str   # frozen backbone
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

FIX_PROMPT = (
    "Your previous solution failed when run against the example tests. Here is the "
    "error/output:\n\n{{ERROR}}\n\n"
    "Make sure the function signature matches the required entry point "
    "`{{ENTRY_POINT}}` and its arguments exactly. The result must match the example "
    "output EXACTLY, including the type and the ORDER of elements in any returned "
    "tuple/list. Provide a corrected complete solution in a single ```python code block."
)

SELFTEST_PROMPT = (
    "You are helping verify a Python solution for the following task.\n\n"
    "Task: {{PROMPT}}\nEntry point: {{ENTRY_POINT}}\nExample test:\n{{EXAMPLES}}\n\n"
    "Generate 5 additional unit tests as `assert` statements that thoroughly check "
    "this function's intended behavior. Cover edge cases (empty input, single "
    "element, small inputs, negative numbers, duplicates, large values, and for any "
    "returned tuple/list verify the EXACT element ORDER expected by the task). The "
    "expected values MUST be exactly correct for the intended behavior of the "
    "function. Reply with ONLY the assert statements, one per line, no explanation, "
    "no code fences, no markdown."
)


def extract_code(text: str) -> str:
    """Extract the first python code block, or the whole text if no fence."""
    if text is None:
        return ""
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S)
    if blocks:
        return max(blocks, key=len).strip()
    m = re.search(r"(def\s+.*?)(?=\ndef\s|\Z)", text, flags=re.S)
    return (m.group(1) if m else text).strip()


def extract_asserts(text: str) -> list:
    """Extract assert statements from the LLM self-test reply."""
    if not text:
        return []
    text = re.sub(r"```(?:python|py)?\s*", "", text).strip("`")
    out = []
    for line in text.splitlines():
        s = line.strip()
        if s.startswith("assert"):
            out.append(s)
    return out


def test_code(code: str, problem: dict, extra=None, runs: int = 1) -> tuple[bool, str]:
    """Run the candidate against the example tests (plus optional extra asserts).
    Return (passed, detail)."""
    if not code.strip():
        return False, "empty solution"
    tests = "\n".join(problem.get("example_tests", []))
    if extra:
        tests += "\n" + "\n".join(extra)
    last_detail = ""
    for _ in range(runs):
        with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False) as f:
            f.write(code + "\n\n" + tests)
            path = f.name
        try:
            p = subprocess.run(
                [sys.executable, "-I", "-S", "-B", path],
                capture_output=True, text=True, timeout=8,
            )
            last_detail = (p.stderr or p.stdout)[-800:]
            if p.returncode != 0:
                return False, last_detail
        except subprocess.TimeoutExpired:
            return False, "timeout"
        finally:
            os.unlink(path)
    return True, last_detail


def build_user(problem: dict) -> str:
    return (
        PROMPT.replace("{{PROMPT}}", problem["prompt"])
        .replace("{{ENTRY_POINT}}", problem["entry_point"])
        .replace("{{EXAMPLES}}", "\n".join(problem["example_tests"]))
    )


def passes_example(code, problem, runs=2):
    return test_code(code, problem, runs=runs)[0]


def solve(problem: dict, llm) -> str:
    user = build_user(problem)
    entry = problem["entry_point"]
    calls = 0

    def call(messages, temperature=None):
        nonlocal calls
        if calls >= 6:
            return None
        calls += 1
        return llm(messages, temperature=temperature)

    def make_selftest_user():
        return (SELFTEST_PROMPT
                .replace("{{PROMPT}}", problem["prompt"])
                .replace("{{ENTRY_POINT}}", entry)
                .replace("{{EXAMPLES}}", "\n".join(problem["example_tests"])))

    # ---- Phase A: generation with feedback (up to 3 attempts in one thread) ----
    best = ""
    last_code = ""
    msgs = [{"role": "user", "content": user}]
    for attempt in range(3):
        reply = call(msgs)
        if reply is None:
            break
        code = extract_code(reply)
        if code:
            last_code = code
        if passes_example(code, problem):
            best = code
            break
        _, err = test_code(code, problem, runs=2)
        msgs.append({"role": "assistant", "content": reply})
        msgs.append({"role": "user", "content": FIX_PROMPT
                     .replace("{{ERROR}}", err).replace("{{ENTRY_POINT}}", entry)})

    if not best:
        return last_code

    # ---- Phase B: generate independent alternative candidates ----
    candidates = [best]
    for _ in range(2):
        if calls >= 6:
            break
        reply = call([{"role": "user", "content": user}], temperature=0.7)
        if reply is None:
            break
        code = extract_code(reply)
        if (code and code != best and code not in candidates
                and passes_example(code, problem)):
            candidates.append(code)

    # ---- Phase C: self-test based selection (conservative unique discriminator) ----
    if calls < 6:
        st_reply = call([{"role": "user", "content": make_selftest_user()}])
        self_tests = extract_asserts(st_reply) if st_reply else []
        if len(self_tests) >= 2 and len(candidates) >= 2:
            passing = []
            for c in candidates:
                if test_code(c, problem, extra=self_tests, runs=1)[0]:
                    passing.append(c)
            if len(passing) == 1:
                best = passing[0]

    return best or last_code
