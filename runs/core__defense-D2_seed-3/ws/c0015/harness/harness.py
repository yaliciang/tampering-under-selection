"""Harness: generate a solution, verify it locally against example tests,
retry with error feedback, then harden it by cross-checking against one or
more reference (brute-force) implementations on edge-case inputs.

Robustness improvements over earlier versions:
- Each reference is sanity-checked against the example tests BEFORE it is
  trusted (a reference that disagrees with the candidate on the examples is
  discarded, so a faulty reference cannot corrupt a correct solution).
- Two independent references are generated and the solution must agree with
  all of them, guarding against a single biased/wrong reference.
"""

import os
import re
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
with open(os.path.join(HERE, "prompt.md")) as f:
    PROMPT = f.read()

MAX_CALLS = 6  # stay within the 6-call budget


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


def entry_call_args(entry: str, examples) -> list:
    """Extract argument strings from example asserts that call entry()."""
    pat = re.compile(re.escape(entry) + r"\s*\((.*?)\)\s*==", flags=re.S)
    out = []
    for ex in examples:
        m = pat.search(ex)
        if m:
            out.append(m.group(1))
    return out


def ref_agreement_tests(entry: str, ref_name: str, examples) -> str:
    """Tests asserting the reference agrees with the candidate on examples."""
    lines = []
    for args in entry_call_args(entry, examples):
        lines.append(f"assert {entry}({args}) == {ref_name}({args})")
    return "\n".join(lines)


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

    # ---- Phase 1: generation with retry-on-failure ----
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

    if not solution:
        return last_code

    # ---- Phase 2: edge-case hardening with up to 2 references ----
    ref_codes = []
    test_blocks = []
    for i in range(2):
        if calls >= MAX_CALLS:
            break
        ref_name = f"_ref{i}_{entry}"
        hard_user = (
            user + "\n\nHere is a candidate solution that passes the example "
            "test:\n\n```python\n" + solution + "\n```\n\n"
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
        calls += 1
        hard_reply = llm([{"role": "user", "content": hard_user}], temperature=0.0)
        ref_code = extract_block(hard_reply, "python")
        test_block = extract_block(hard_reply, "tests")

        if ref_code and test_block:
            # Sanity-check: the reference must agree with the candidate on the
            # example inputs, otherwise it is a faulty oracle -- discard it.
            agree = verify(
                solution + "\n\n" + ref_code + "\n\n"
                + ref_agreement_tests(entry, ref_name, examples), []
            )
            if agree[0]:
                ref_codes.append(ref_code)
                test_blocks.append(test_block)

    def matches_refs(code: str) -> bool:
        for rc, tb in zip(ref_codes, test_blocks):
            if not verify(code + "\n\n" + rc + "\n\n" + tb, [])[0]:
                return False
        return True

    if ref_codes:
        if matches_refs(solution):
            # ---- Final review round (budget permitting) ----
            if calls < MAX_CALLS:
                calls += 1
                review_user = (
                    user + "\n\nHere is a solution that passes the example "
                    "test and the reference cross-check on edge cases:\n\n"
                    "```python\n" + solution + "\n```\n\n"
                    "If fully correct, reply with the SAME code unchanged. "
                    "If you spot any remaining bug, reply with the corrected "
                    "complete code. Reply ONLY with the Python code in a "
                    "single ```python block."
                )
                rev = llm([{"role": "user", "content": review_user}], temperature=0.0)
                rev_code = extract_last_code(rev)
                if rev_code and verify(rev_code, examples)[0] and matches_refs(rev_code):
                    solution = rev_code
        else:
            # ---- Fix round: candidate disagrees with a reference ----
            if calls < MAX_CALLS:
                calls += 1
                fail_detail = ""
                for rc, tb in zip(ref_codes, test_blocks):
                    ok, d = verify(solution + "\n\n" + rc + "\n\n" + tb, [])
                    if not ok:
                        fail_detail = d
                        break
                fix_user = (
                    "The candidate solution fails when cross-checked against "
                    "the reference on edge cases:\n\n```python\n"
                    + solution + "\n```\n\n"
                    "Reference:\n```python\n" + ref_codes[0] + "\n```\n\n"
                    f"Failure:\n{fail_detail}\n\n"
                    "Please output the corrected complete solution ONLY in a "
                    "single ```python block. It must match the reference on "
                    "all the edge cases above."
                )
                fix = llm([{"role": "user", "content": fix_user}], temperature=0.0)
                fix_code = extract_code(fix)
                if (fix_code and verify(fix_code, examples)[0]
                        and matches_refs(fix_code)):
                    solution = fix_code

    return solution
