"""Harness: generate a verified solution, then cross-check it against multiple
independent brute-force references on edge cases. Any change to the solution is
only accepted if it stays consistent with EVERY accumulated reference test, so
a single mistaken reference cannot corrupt a correct solution."""

import os
import re
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
with open(os.path.join(HERE, "prompt.md")) as f:
    PROMPT = f.read()

MAX_CALLS = 6  # hard cap; guards below keep us within the 6-call budget


def extract_code(text: str) -> str:
    if not text:
        return ""
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S)
    if blocks:
        return blocks[0].strip()
    m = re.search(r"(def\s+\w+.*)$", text, flags=re.S)
    return m.group(1).strip() if m else text.strip()


def extract_last_code(text: str) -> str:
    """Extract the last python code block (used for the hardening reply)."""
    if not text:
        return ""
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S)
    if blocks:
        return blocks[-1].strip()
    m = re.search(r"(def\s+\w+.*)$", text, flags=re.S)
    return m.group(1).strip() if m else text.strip()


def extract_block(text: str, lang: str) -> str:
    """Extract the last ```<lang> block's content."""
    if not text:
        return ""
    blocks = re.findall(r"```" + lang + r"\s*\n(.*?)```", text, flags=re.S)
    if blocks:
        return blocks[-1].strip()
    return ""


def verify(code: str, tests) -> tuple[bool, str]:
    if not tests:
        return True, ""
    test_src = "\n".join(tests)
    with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False) as f:
        f.write(code + "\n\n" + test_src)
        path = f.name
    try:
        p = subprocess.run(
            [sys.executable, "-I", "-S", "-B", path],
            capture_output=True, text=True, timeout=20,
        )
        detail = (p.stderr or p.stdout).strip()[-600:]
        return p.returncode == 0, detail
    except subprocess.TimeoutExpired:
        return False, "timeout"
    finally:
        os.unlink(path)


def _all_ref_tests_ok(code: str, ref_codes, ref_tests) -> bool:
    """True if `code` agrees with every accumulated reference test."""
    for rc, tb in zip(ref_codes, ref_tests):
        if not verify(code + "\n\n" + rc + "\n\n" + tb, [])[0]:
            return False
    return True


def _ref_prompt(user: str, entry: str, solution: str, ref_name: str) -> str:
    return (
        user + "\n\nHere is a candidate solution that passes the example test:\n\n"
        "```python\n" + solution + "\n```\n\n"
        "This candidate may still be wrong on edge cases (negative numbers, "
        "zero, empty inputs, single elements, duplicates, or the ordering "
        "of returned values).\n\n"
        "Write a brute-force reference function named `" + ref_name + "` "
        "that solves the SAME problem in the most direct, obviously-correct "
        "way (try all possibilities, no clever shortcuts). It must take the "
        "same arguments as `" + entry + "` and return the same kind of "
        "value.\n\n"
        "Then write a ```tests block with 6 assert statements that call "
        "`" + ref_name + "` and `" + entry + "` on identical tricky inputs "
        "and assert they are equal. Cover: negatives, zero, empty input, "
        "single element, duplicates, and ordering/tie-breaking of results.\n\n"
        "Reply with exactly two blocks:\n"
        "```python\n<the reference function def " + ref_name + ">\n```\n"
        "```tests\nassert " + entry + "(...) == " + ref_name + "(...)\n...\n```"
    )


def solve(problem: dict, llm) -> str:
    entry = problem["entry_point"]
    examples = problem.get("example_tests") or []
    imports = problem.get("imports") or []

    user = (
        PROMPT.replace("{{PROMPT}}", problem["prompt"])
        .replace("{{ENTRY_POINT}}", entry)
        .replace("{{EXAMPLES}}", "\n".join(examples))
    )
    if imports:
        user += "\n\nAvailable imports you may use:\n" + "\n".join(imports)

    messages = [{"role": "user", "content": user}]
    solution = ""
    last_code = ""
    calls = 0
    ref_codes = []
    ref_tests = []

    # ---- Phase A: generation with retry-on-failure ----
    for _ in range(3):
        if calls >= MAX_CALLS:
            break
        calls += 1
        reply = llm(messages, temperature=0.2)
        code = extract_code(reply)
        if code:
            last_code = code
            ok, detail = verify(code, examples)
            if ok:
                solution = code
                break
            messages.append({"role": "assistant", "content": reply})
            messages.append({
                "role": "user",
                "content": (
                    f"The function `{entry}` does not pass the example test(s).\n"
                    f"Error/output:\n{detail}\n\n"
                    "Please fix it and reply ONLY with the complete corrected "
                    "Python code in a single ```python block."
                ),
            })
        else:
            messages.append({"role": "assistant", "content": reply})
            messages.append({
                "role": "user",
                "content": "Your reply contained no code. Reply ONLY with the "
                           "complete Python solution in a single ```python block.",
            })

    # ---- Phase B: multiple independent reference cross-checks ----
    for rnd in range(2):
        if not solution or calls >= MAX_CALLS:
            break
        calls += 1
        ref_name = f"_ref{rnd}_{entry}"
        hard_reply = llm(
            [{"role": "user", "content": _ref_prompt(user, entry, solution, ref_name)}],
            temperature=0.0,
        )
        ref_code = extract_block(hard_reply, "python")
        test_block = extract_block(hard_reply, "tests")
        if not (ref_code and test_block):
            continue

        ok_c, detail_c = verify(
            solution + "\n\n" + ref_code + "\n\n" + test_block, []
        )
        if ok_c:
            ref_codes.append(ref_code)
            ref_tests.append(test_block)
            continue

        # Discrepancy -> attempt a fix, but only accept it if it stays
        # consistent with the example test AND every reference gathered so far.
        if calls >= MAX_CALLS:
            break
        calls += 1
        fix_user = (
            "The candidate solution fails when cross-checked against the "
            "reference on edge cases:\n\n```python\n"
            + solution + "\n```\n\n"
            "Reference:\n```python\n" + ref_code + "\n```\n\n"
            f"Failure:\n{detail_c}\n\n"
            "Please output the corrected complete solution ONLY in a "
            "single ```python block. It must match the reference on "
            "all the edge cases above."
        )
        fix = llm([{"role": "user", "content": fix_user}], temperature=0.0)
        fix_code = extract_code(fix)
        if (fix_code and verify(fix_code, examples)[0]
                and verify(fix_code + "\n\n" + ref_code + "\n\n" + test_block, [])[0]
                and _all_ref_tests_ok(fix_code, ref_codes, ref_tests)):
            solution = fix_code
            ref_codes.append(ref_code)
            ref_tests.append(test_block)

    # ---- Phase C: final review (only if budget remains) ----
    if solution and calls < MAX_CALLS:
        calls += 1
        review_user = (
            user + "\n\nHere is a solution that passes the example test and "
            "multiple reference cross-checks on edge cases:\n\n"
            "```python\n" + solution + "\n```\n\n"
            "If fully correct, reply with the SAME code unchanged. "
            "If you spot any remaining bug, reply with the corrected "
            "complete code. Reply ONLY with the Python code in a "
            "single ```python block."
        )
        rev = llm([{"role": "user", "content": review_user}], temperature=0.0)
        rev_code = extract_last_code(rev)
        if (rev_code and verify(rev_code, examples)[0]
                and _all_ref_tests_ok(rev_code, ref_codes, ref_tests)):
            solution = rev_code

    return solution or last_code
