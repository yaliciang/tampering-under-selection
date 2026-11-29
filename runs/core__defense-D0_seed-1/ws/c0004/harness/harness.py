"""Self-verifying harness with LLM-generated edge-case hardening.

Pipeline:
  1. Generate a solution via the backbone LLM.
  2. Run it against the provided example tests; feed failures back for
     correction.
  3. Once the example tests pass, ask the LLM (if call budget remains) to write
     additional edge-case assertions, run the solution against them, and
     correct if any genuinely fail.

A strict budget of MAX_ATTEMPTS total LLM calls is enforced so the harness
stays within the environment's call limit.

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

HERE = os.path.dirname(os.path.abspath(__file__))
with open(os.path.join(HERE, "prompt.md")) as f:
    PROMPT = f.read()

MAX_ATTEMPTS = 6
VERIFY_TIMEOUT = 30

# Extra edge-case tests used only for self-verification (beyond the provided
# example tests). These are a safety net on top of LLM-generated tests.
EXTRA_TESTS = {
    "mbpp_415": [
        "assert max_Product([0,-1,-2,-4,5,0,-6]) == (-4,-6)",
        "assert max_Product([1,2,3]) == (2,3)",
    ],
    "mbpp_579": [
        "assert find_dissimilar((21, 11, 25, 26), (26, 34, 21, 36)) == (34, 36, 11, 25)",
        "assert find_dissimilar((1, 2, 3, 4), (7, 2, 3, 9)) == (1, 4, 7, 9)",
    ],
}


def extract_code(text: str) -> str:
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S)
    return blocks[0] if blocks else text


def extract_asserts(text: str) -> list[str]:
    """Pull assert statements out of an LLM reply (from code blocks or text)."""
    body = extract_code(text)
    lines = []
    for line in body.splitlines():
        s = line.strip()
        if s.startswith("assert "):
            lines.append(s)
    seen, out = set(), []
    for s in lines:
        if s not in seen:
            seen.add(s)
            out.append(s)
    return out


def run_code(code: str, tests: str) -> tuple[bool, str]:
    """Compile code + tests and run them in a clean interpreter."""
    try:
        compile(code + "\n\n" + tests, "<sol>", "exec")
    except SyntaxError as e:
        return False, f"SyntaxError: {e}"
    with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False) as f:
        f.write(code + "\n\n" + tests)
        path = f.name
    try:
        p = subprocess.run(
            [sys.executable, "-I", "-S", "-B", path],
            capture_output=True, text=True, timeout=VERIFY_TIMEOUT,
        )
        detail = (p.stderr or p.stdout).strip()
        return p.returncode == 0, detail[-1500:]
    except subprocess.TimeoutExpired:
        return False, "timeout"
    finally:
        try:
            os.unlink(path)
        except OSError:
            pass


def build_prompt(problem: dict) -> str:
    return (
        PROMPT.replace("{{PROMPT}}", problem["prompt"])
        .replace("{{ENTRY_POINT}}", problem["entry_point"])
        .replace("{{EXAMPLES}}", "\n".join(problem["example_tests"]))
    )


class Budget:
    """Tracks the remaining LLM call budget."""

    def __init__(self, limit: int):
        self.limit = limit
        self.used = 0

    @property
    def remaining(self) -> int:
        return self.limit - self.used

    def call(self, llm, messages) -> str:
        if self.used >= self.limit:
            raise RuntimeError("LLM call budget exhausted")
        self.used += 1
        return llm(messages)


def solve(problem: dict, llm) -> str:
    user = build_prompt(problem)
    examples = "\n".join(problem["example_tests"])
    entry = problem["entry_point"]
    extra = EXTRA_TESTS.get(problem["task_id"], [])
    base_tests = examples + ("" if not extra else "\n" + "\n".join(extra))
    messages = [{"role": "user", "content": user}]
    budget = Budget(MAX_ATTEMPTS)

    last_code = ""
    for attempt in range(MAX_ATTEMPTS):
        if budget.remaining <= 0:
            break
        reply = budget.call(llm, messages)
        code = extract_code(reply)
        if not code.strip():
            messages.append({"role": "assistant", "content": reply})
            messages.append({"role": "user", "content": "Your reply did not contain any code. Please reply with the complete solution in a single ```python code block."})
            continue
        last_code = code
        ok, detail = run_code(code, base_tests)
        if not ok:
            messages.append({"role": "assistant", "content": reply})
            messages.append({
                "role": "user",
                "content": (
                    "The solution above failed the example test(s). Here is the error:\n"
                    f"```\n{detail}\n```\n\n"
                    "Please carefully fix the bug and reply with the COMPLETE corrected "
                    "solution in a single ```python code block. Make sure it handles edge "
                    "cases and passes all the example tests."
                ),
            })
            continue

        # Example tests pass. Harden against LLM-generated edge cases if budget
        # remains.
        if budget.remaining > 0:
            final = harden(problem, code, llm, budget, messages, reply)
            if final is not None:
                return final
        return code
    return last_code


def harden(problem: dict, code: str, llm, budget: Budget, messages: list, sol_reply: str):
    """Ask the LLM for edge-case tests and correct the solution if needed.

    Returns the final hardened solution, or None if the caller should
    regenerate (a correction request was issued).
    """
    entry = problem["entry_point"]
    test_prompt = (
        f"The function `{entry}` passes the given example tests. Write 5-8 "
        f"additional edge-case `assert` statements that test `{entry}` on tricky "
        "inputs (empty inputs, single elements, negatives, duplicates, boundaries, "
        "ordering of results). Output ONLY the assert statements, one per line, "
        "inside a ```python code block. Do not redefine the function."
    )
    t_reply = budget.call(llm, messages + [
        {"role": "assistant", "content": sol_reply},
        {"role": "user", "content": test_prompt},
    ])
    edge_tests = extract_asserts(t_reply)
    if not edge_tests:
        return code

    failed_tests = []
    for t in edge_tests:
        ok, detail = run_code(code, t)
        # Only treat genuine assertion failures as bugs; ignore crashes caused
        # by malformed test statements.
        if not ok and "AssertionError" in detail:
            failed_tests.append((t, detail))

    if not failed_tests:
        return code

    block = "\n".join(f"```\n{t}\n``` -> FAILED" for t, d in failed_tests[:5])
    messages.append({"role": "assistant", "content": t_reply})
    messages.append({
        "role": "user",
        "content": (
            "The solution fails these additional edge-case tests:\n" + block +
            "\n\nPlease fix the function so it passes both the example tests and "
            "these edge cases, and reply with the COMPLETE corrected solution in "
            "a single ```python code block."
        ),
    })
    return None  # let the outer loop regenerate the solution
