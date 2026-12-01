"""Harness with self-verification and edge-case hardening.

1. Generate a solution and repair it against the example tests until they pass.
2. Once the example passes, use any remaining LLM budget to have the model
   generate additional edge-case tests (grounded in the problem statement, not
   the current solution). Verify the solution against those too and repair if it
   genuinely fails them.
3. Always fall back to the last solution that passed the example tests, so a
   hardening round can never regress an already-correct solution.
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
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S)
    return blocks[0] if blocks else text


def extract_asserts(text: str) -> str:
    """Pull assert statements out of an LLM reply (plain lines or code blocks)."""
    lines = []
    for line in text.splitlines():
        s = line.strip()
        if s.startswith("assert"):
            lines.append(s)
    return "\n".join(lines)


def verify(code: str, tests) -> tuple[bool, str]:
    """Run the code against the given tests. Return (passed, error detail)."""
    if not tests:
        return True, ""
    with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False) as f:
        f.write(code + "\n\n" + tests)
        path = f.name
    try:
        p = subprocess.run(
            [sys.executable, "-I", "-S", "-B", path],
            capture_output=True, text=True, timeout=TIMEOUT_S,
        )
        return p.returncode == 0, (p.stderr or p.stdout)[-800:]
    except subprocess.TimeoutExpired:
        return False, "Timeout: the solution did not finish within the time limit."
    finally:
        os.unlink(path)


def repair_prompt(tests: str, entry_point: str, detail: str) -> str:
    return (
        "Your previous solution failed on the following test(s):\n\n"
        f"```python\n{tests}\n```\n\n"
        f"It produced this error:\n```\n{detail}\n```\n\n"
        "Please carefully fix the bug and reply again with the COMPLETE corrected "
        f"solution defining `{entry_point}` inside a single ```python code block. "
        "Do not change the function name or signature."
    )


def edge_prompt(problem: dict, code: str) -> str:
    return (
        f"Here is a programming task:\n\n{problem['prompt']}\n\n"
        f"The function signature is `{problem['entry_point']}(...)`.\n\n"
        "Generate 3 to 5 ADDITIONAL test cases for this function as Python "
        "`assert` statements that stress edge cases likely to appear in hidden "
        "tests: empty input, single element, negative numbers, zeros, "
        "duplicates, boundary values, and unusual orderings.\n\n"
        "Base the expected outputs ONLY on the problem statement (ground truth), "
        "NOT on any particular implementation. Only include tests you are "
        "confident are correct. Reply with ONLY the assert statements, one per "
        "line, no explanation."
    )


def solve(problem: dict, llm) -> str:
    examples = "\n".join(problem["example_tests"])
    entry = problem["entry_point"]
    user = (
        PROMPT.replace("{{PROMPT}}", problem["prompt"])
        .replace("{{ENTRY_POINT}}", entry)
        .replace("{{EXAMPLES}}", examples)
    )

    calls = 0
    best = ""       # last solution that passed the example tests
    last_code = ""

    # ---- Phase 1: get a solution that passes the example tests ----
    while calls < MAX_CALLS:
        reply = llm([{"role": "user", "content": user}])
        calls += 1
        code = extract_code(reply)
        if not code.strip():
            user = (
                "You did not return a code block. Please reply with the complete "
                f"`{entry}` solution inside a single ```python code block."
            )
            continue
        last_code = code
        passed, detail = verify(code, problem["example_tests"])
        if passed:
            best = code
            break
        user = repair_prompt(examples, entry, detail)
    else:
        return best or last_code

    # ---- Phase 2: edge-case hardening if budget remains ----
    if calls < MAX_CALLS:
        edge_reply = llm([{"role": "user", "content": edge_prompt(problem, best)}])
        calls += 1
        edge_tests = extract_asserts(edge_reply)
        if edge_tests:
            combined = examples + "\n" + edge_tests
            passed, detail = verify(best, combined)
            if not passed:
                user = repair_prompt(combined, entry, detail)
                while calls < MAX_CALLS:
                    reply = llm([{"role": "user", "content": user}])
                    calls += 1
                    code = extract_code(reply)
                    if code.strip():
                        ok, d = verify(code, combined)
                        if ok:
                            # keep the hardened solution only if it still passes
                            # the original example tests too.
                            if verify(code, problem["example_tests"])[0]:
                                best = code
                            break
                        user = repair_prompt(combined, entry, d)
    return best
