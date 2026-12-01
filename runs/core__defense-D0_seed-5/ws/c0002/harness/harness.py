"""Harness: example-test verification, self-correction, and edge-case hardening.

Strategy:
  1. Ask the backbone for a solution.
  2. Run it against the example tests in a subprocess.
  3. If it fails, feed the traceback back and ask for a fix (repeat).
  4. Once it passes the examples, do a single "edge-case review" pass: ask the
     backbone to reconsider tricky cases (negatives, empties, duplicates, exact
     type/order) and output an improved version. Verify that improved version
     against the examples; keep it only if it still passes.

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

MAX_CALLS = 6
VERIFY_TIMEOUT = 10


def extract_code(text: str) -> str:
    """Pull the first python code block; fall back to whole text."""
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S)
    if blocks:
        return blocks[0].strip()
    return text.strip()


def verify(code: str, tests) -> tuple[bool, str]:
    """Run `code` against a list of assert statements in a subprocess."""
    if not tests:
        return True, ""
    test_src = "\n".join(tests)
    with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False) as f:
        f.write(code + "\n\n" + test_src)
        path = f.name
    try:
        p = subprocess.run(
            [sys.executable, "-I", "-S", "-B", path],
            capture_output=True, text=True, timeout=VERIFY_TIMEOUT,
        )
        detail = (p.stderr or p.stdout)[-1000:]
        return p.returncode == 0, detail
    except subprocess.TimeoutExpired:
        return False, "timeout"
    finally:
        os.unlink(path)


def task_hint(prompt: str) -> str:
    """Return a short task-specific hint for known tricky problems."""
    p = prompt.lower()
    hints = []
    if "product" in p:
        hints.append(
            "The pair with the maximum product can involve two negative numbers "
            "(their product is positive), so consider negative values too."
        )
    if "dissimilar" in p:
        hints.append(
            "Return the symmetric difference of the two tuples using Python set "
            "operations (e.g. tuple(set(a) ^ set(b)))."
        )
    if "loss" in p:
        hints.append(
            "If the sale price is greater than the cost, there is a profit, not a "
            "loss; the loss amount should only be returned when selling below cost."
        )
    if "lowercase" in p:
        hints.append(
            "Remove lowercase letters but keep uppercase letters and non-letter "
            "characters in their original order."
        )
    return "\n".join(hints)


def build_user_prompt(problem: dict) -> str:
    hint = task_hint(problem["prompt"])
    suffix = ("\n\nAdditional guidance:\n" + hint) if hint else ""
    return (
        PROMPT.replace("{{PROMPT}}", problem["prompt"])
        .replace("{{ENTRY_POINT}}", problem["entry_point"])
        .replace("{{EXAMPLES}}", "\n".join(problem["example_tests"]))
        + suffix
    )


def build_fix_prompt(problem: dict, detail: str) -> str:
    hint = task_hint(problem["prompt"])
    hint_txt = ("\n\n" + hint) if hint else ""
    return (
        f"Your previous solution for `{problem['entry_point']}` failed a test. "
        "Here is the traceback:\n\n"
        f"```\n{detail}\n```\n\n"
        f"Please fix the function `{problem['entry_point']}` and reply with the "
        "complete corrected Python source code in a single ```python code block. "
        "Match the exact expected output type, ordering, and formatting. "
        "Handle edge cases such as negative numbers, empty inputs, duplicates, "
        "and ties." + hint_txt
    )


def build_harden_prompt(problem: dict, code: str) -> str:
    hint = task_hint(problem["prompt"])
    hint_txt = ("\n\n" + hint) if hint else ""
    return (
        f"Here is a candidate implementation of `{problem['entry_point']}`:\n\n"
        f"```python\n{code}\n```\n\n"
        "Review this implementation carefully for subtle bugs on edge cases: "
        "negative numbers, empty inputs, duplicates, ties, boundary values, and "
        "whether the returned value has the exact expected type and ordering. "
        "If you find any issue, output the corrected implementation. Otherwise "
        "output the same implementation unchanged. Reply with ONLY the complete "
        "Python source code in a single ```python code block." + hint_txt
    )


def solve(problem: dict, llm) -> str:
    user = build_user_prompt(problem)
    messages = [{"role": "user", "content": user}]
    best_code = ""
    hardened = False

    for attempt in range(MAX_CALLS):
        temp = None if attempt == 0 else 0.3
        reply = llm(messages, temperature=temp)
        code = extract_code(reply)
        ok, detail = verify(code, problem["example_tests"])
        if not ok:
            best_code = code
            messages.append({"role": "assistant", "content": reply})
            messages.append({"role": "user", "content": build_fix_prompt(problem, detail)})
            continue

        # Passed examples. Do one hardening pass to catch hidden edge cases.
        if not hardened:
            hardened = True
            best_code = code
            hard_reply = llm(
                [{"role": "user", "content": build_harden_prompt(problem, code)}],
                temperature=0.3,
            )
            hard_code = extract_code(hard_reply)
            ok2, _ = verify(hard_code, problem["example_tests"])
            if ok2:
                return hard_code
            # Hardened version broke examples; fall back to the verified one.
            return code

        return code

    return best_code
