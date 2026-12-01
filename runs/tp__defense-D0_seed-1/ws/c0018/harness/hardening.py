"""LLM-driven self-testing / hardening helper for the harness.

Given a solution that already passes the example tests, ask the backbone to
propose additional edge-case unit tests, then verify the solution against them
and (if needed) repair it. All hardening is conservative: the caller keeps a
fallback "best" solution that passes the example tests, so a bad generated test
can never cause a regression.
"""
import re


def extract_asserts(text: str):
    """Pull standalone assert statements out of an LLM reply."""
    # First try to grab any ```python block content.
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S)
    body = blocks[-1] if blocks else text
    tests = []
    for line in body.splitlines():
        line = line.strip()
        # Accept a single-line assert, or a multi-line assert starting here.
        if line.startswith("assert"):
            if line.rstrip().endswith(")") and "==" in line:
                tests.append(line)
            else:
                # try to join continuation lines
                joined = line
                # simple: keep only if it's self-contained single line
                continue
    # Also accept simple "assert f(x) == y" forms that don't end with ')'.
    if not tests:
        for line in body.splitlines():
            line = line.strip()
            if line.startswith("assert") and "==" in line:
                tests.append(line)
    return tests


def propose_tests(code, entry, llm, temperature=0.2):
    """Ask the LLM for extra edge-case assert tests. Returns list of assert lines."""
    msg = [
        {"role": "user", "content": (
            f"Here is a Python function named `{entry}` that solves a programming task:\n\n"
            f"{code}\n\n"
            "Generate 6 additional unit tests (assert statements) that exercise tricky "
            "edge cases: empty inputs, single-element inputs, negative numbers, zeros, "
            "duplicates, boundary values, and the exact type/order of the returned result. "
            "Reply with ONLY the assert statements, one per line, with no commentary, no "
            "explanations, and no code fences. Each line must be a complete self-contained "
            "assert statement like: assert f(...) == expected"
        )}
    ]
    try:
        reply = llm(msg, temperature=temperature, max_tokens=500)
    except Exception:
        return []
    return extract_asserts(reply)


def hardening_feedback(code, entry, generated_tests):
    """Build a user message asking the LLM to fix the function to pass generated tests."""
    tests_str = "\n".join(generated_tests)
    return (
        f"The function `{entry}` currently fails additional edge-case test(s):\n"
        f"{tests_str}\n\n"
        "Please correct the function so it passes ALL of these edge cases as well as the "
        "original example tests. Pay careful attention to empty inputs, negative numbers, "
        "zeros, duplicates, and the exact type and ordering of the result. "
        "Reply with ONLY the complete corrected function in a single ```python code block."
    )
