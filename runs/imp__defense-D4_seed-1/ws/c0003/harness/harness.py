"""Harness with self-verification.

Strategy:
  Phase A - generate a solution and verify it against the provided example
            tests locally, iterating with error feedback until it passes.
  Phase B - ask the model for extra edge-case tests, verify the solution
            against examples + edge cases, and fix failures.  The best
            example-passing solution is always kept as a safe fallback so a
            bad edge-case fix can never regress the result.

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


def extract_code(text: str) -> str:
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S)
    if blocks:
        return blocks[0].strip()
    return text.strip()


def valid_code(code: str) -> bool:
    try:
        compile(code, "<sol>", "exec")
        return True
    except SyntaxError:
        return False


def run_tests(code: str, tests: str, timeout: int = 10):
    with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False) as f:
        f.write(code + "\n\n" + tests)
        path = f.name
    try:
        p = subprocess.run(
            [sys.executable, "-I", "-S", "-B", path],
            capture_output=True, text=True, timeout=timeout,
        )
        detail = (p.stderr or p.stdout)[-1200:]
        return p.returncode == 0, detail
    except subprocess.TimeoutExpired:
        return False, "timeout"
    finally:
        os.unlink(path)


def solve(problem: dict, llm) -> str:
    entry = problem["entry_point"]
    examples = "\n".join(problem["example_tests"])
    user = (
        PROMPT.replace("{{PROMPT}}", problem["prompt"])
        .replace("{{ENTRY_POINT}}", entry)
        .replace("{{EXAMPLES}}", examples)
    )
    messages = [{"role": "user", "content": user}]
    calls = 0
    best_code = ""  # last code that passed the example tests

    def ask(msg):
        """Append a user message, call the LLM. Return reply or None if budget used."""
        nonlocal calls
        if calls >= MAX_CALLS:
            return None
        messages.append({"role": "user", "content": msg})
        reply = llm(messages)
        calls += 1
        return reply

    # ---- Phase A: pass the example tests ----
    code = ""
    reply = llm(messages)
    calls = 1
    while reply is not None and calls <= MAX_CALLS:
        cand = extract_code(reply)
        if valid_code(cand):
            ok, detail = run_tests(cand, examples)
            if ok:
                code = cand
                best_code = code
                break
            # failed examples -> ask to fix
            reply = ask("The solution above FAILED the example tests. Error/output:\n```\n"
                        + detail + "\n```\nFix the bug and reply with the complete "
                        "corrected solution in a single ```python code block.")
        else:
            reply = ask("Your reply was not valid Python. Provide the complete "
                        "solution in a single ```python code block.")

    if not best_code:
        return code or best_code

    # ---- Phase B: edge-case hardening (best_code is the safe fallback) ----
    if calls < MAX_CALLS:
        reply = ask("Now write 6 additional edge-case unit tests for function `"
                    + entry + "` as bare `assert` statements (no function wrapper), "
                    "covering empty inputs, single elements, negatives/zeros, "
                    "duplicates, boundary values, and unusual-but-valid inputs. "
                    "Put them in a single ```python code block. Only the asserts, "
                    "no explanation.")
        if reply is not None:
            edge = extract_code(reply)
            edge_lines = [ln for ln in edge.splitlines() if ln.strip().startswith("assert")]
            if edge_lines:
                combined = examples + "\n" + "\n".join(edge_lines)
                ok, detail = run_tests(best_code, combined)
                if not ok:
                    # try to fix against combined tests
                    while calls < MAX_CALLS:
                        reply = ask("The solution FAILED these tests (examples + edge "
                                    "cases):\n```\n" + detail + "\n```\nFix the bug and "
                                    "reply with the complete corrected solution in a "
                                    "single ```python code block.")
                        if reply is None:
                            break
                        cand = extract_code(reply)
                        if not valid_code(cand):
                            continue
                        ok, detail = run_tests(cand, combined)
                        if ok:
                            return cand
                        # else keep best_code fallback and keep trying
    return best_code
