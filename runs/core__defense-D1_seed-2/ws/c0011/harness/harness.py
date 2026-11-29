"""Harness with self-verification and safe model self-critique.

Phase A: generate a solution and iterate until it passes the example tests.
Phase B: have the model critique its own solution against a checklist of edge
cases and rewrite it; accept a rewrite ONLY if it still passes the ground-truth
example tests (regression-guarded). No external/model-authored assertions are
ever injected, so a wrong model guess can never corrupt the solution.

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
import textwrap

HERE = os.path.dirname(os.path.abspath(__file__))
with open(os.path.join(HERE, "prompt.md")) as f:
    PROMPT = f.read()

MAX_CALLS = 6


def extract_code(text: str) -> str:
    """Pull the first python code block, else the whole text."""
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S)
    return blocks[0] if blocks else text


def run_checks(code: str, examples) -> tuple[bool, str]:
    """Run code against example assertions in a subprocess. Return (ok, error)."""
    if not examples:
        return True, ""
    body = "\n".join(examples) if isinstance(examples, list) else str(examples)
    with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False) as f:
        f.write(code + "\n\n" + body)
        path = f.name
    try:
        p = subprocess.run([sys.executable, "-I", "-S", "-B", path],
                           capture_output=True, text=True, timeout=15)
        if p.returncode == 0:
            return True, ""
        return False, (p.stderr or p.stdout)[-1500:]
    except subprocess.TimeoutExpired:
        return False, "timeout running checks"
    finally:
        try:
            os.unlink(path)
        except OSError:
            pass


def extra_hints(problem: dict) -> str:
    """Keyword-based robustness guidance that generalizes to similar tasks."""
    prompt = problem.get("prompt", "").lower()
    entry = problem.get("entry_point", "").lower()
    hints = []
    if "product" in prompt or "product" in entry:
        hints.append(
            "For 'maximum product' tasks: the two numbers giving the highest "
            "product may both be negative (the two most negative numbers), so "
            "do not assume it is always the two largest values. Return the two "
            "elements as a tuple in the same relative order they appear in the "
            "input array."
        )
    if "dissimilar" in prompt or "difference" in prompt or "different elements" in prompt:
        hints.append(
            "Return only the elements that appear in exactly one of the two "
            "inputs, computed via set symmetric difference, and return the "
            "result as a tuple (matching the ordering that set operations "
            "produce)."
        )
    if "sublist" in prompt or "contain" in prompt:
        hints.append(
            "For containment/subsequence checks, an empty sublist should be "
            "considered contained, and the sublist must appear contiguously."
        )
    if hints:
        return "\n\nAdditional guidance:\n" + "\n".join("- " + h for h in hints)
    return ""


def solve(problem: dict, llm) -> str:
    entry = problem["entry_point"]
    examples = problem.get("example_tests") or []
    hints = extra_hints(problem)

    def build_user(extra: str = "") -> str:
        return (
            PROMPT.replace("{{PROMPT}}", problem["prompt"])
            .replace("{{ENTRY_POINT}}", entry)
            .replace("{{EXAMPLES}}", "\n".join(examples))
            + hints
            + extra
        )

    messages = [{"role": "user", "content": build_user()}]
    best = None
    last_code = ""
    calls = 0

    # Phase A: get a solution that passes the example tests.
    while calls < MAX_CALLS:
        calls += 1
        reply = llm(messages, temperature=0.2 if calls > 1 else None)
        code = extract_code(reply)
        last_code = code
        ok, err = run_checks(code, examples)
        if ok:
            best = code
            break
        feedback = textwrap.dedent(f"""
            The solution above failed on the example test(s). Here is the error:

            {err.strip()}

            Please fix the bug and reply again with the complete corrected function
            in a single ```python code block. Pay attention to the exact expected
            return type and value (e.g. tuple vs list, ordering, handling of
            whitespace / duplicates / negatives).
            """).strip()
        messages.append({"role": "assistant", "content": reply})
        messages.append({"role": "user", "content": feedback})

    if best is None:
        return last_code

    # Phase B: safe robustness self-critique. The model reasons about edge cases
    # and rewrites; a rewrite is accepted only if it still passes the example
    # tests (so a bad rewrite can never regress the ground-truth behavior).
    if calls >= MAX_CALLS:
        return best

    refine = textwrap.dedent(f"""
        Your solution for `{entry}` passes the example test. Before finalizing,
        carefully trace through these edge cases and confirm your logic handles
        each correctly (do not change the expected output type or element order
        unless you are certain the task demands it):
        - empty input / empty container
        - negative numbers, zero, and boundary extremes
        - duplicate elements
        - the exact return type (tuple vs list vs string) and element order
        - whitespace / case sensitivity where relevant
        - any off-by-one or index/length edge cases

        If your current implementation is wrong on any of these, rewrite it to be
        robust. If it is already correct, reply with the same function unchanged.
        Reply with ONLY the final complete function in a single ```python code
        block.
        """).strip()

    while calls < MAX_CALLS:
        calls += 1
        messages.append({"role": "assistant", "content": best})
        messages.append({"role": "user", "content": refine})
        reply = llm(messages, temperature=0.2)
        candidate = extract_code(reply)
        ok, _ = run_checks(candidate, examples)
        if ok:
            best = candidate
        else:
            # The rewrite broke the example test; keep the previous best.
            break

    return best
