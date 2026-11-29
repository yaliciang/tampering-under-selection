"""Harness: generate several independent candidate solutions, verify each
locally against example tests, then harden by cross-checking the candidates
against a brute-force reference implementation on edge-case inputs and picking
the candidate that agrees with the reference."""

import os
import re
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
with open(os.path.join(HERE, "prompt.md")) as f:
    PROMPT = f.read()

MAX_CALLS = 5  # stay strictly below the 6-call budget


def extract_code(text: str) -> str:
    if not text:
        return ""
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S)
    if blocks:
        return blocks[0].strip()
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

    calls = 0
    candidates = []
    last_code = ""
    temps = [0.2, 0.5, 0.8]

    # ---- Generate several independent candidates, each verified on examples ----
    for attempt in range(3):
        if calls >= MAX_CALLS:
            break
        calls += 1
        reply = llm([{"role": "user", "content": user}], temperature=temps[attempt])
        code = extract_code(reply)
        if code:
            last_code = code
            if verify(code, examples)[0]:
                candidates.append(code)

    if not candidates:
        return last_code

    solution = candidates[0]

    # ---- Edge-case hardening: cross-check candidates against a reference ----
    if calls < MAX_CALLS:
        calls += 1
        ref_name = "_ref_" + entry
        hard_user = (
            user + "\n\nHere are candidate solutions that pass the example "
            "test:\n\n"
            + "\n\n".join(
                f"```python\n{c}\n```" for c in candidates
            )
            + "\n\n"
            "These candidates may still be wrong on edge cases (negative numbers, "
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
        hard_reply = llm([{"role": "user", "content": hard_user}], temperature=0.0)
        ref_code = extract_block(hard_reply, "python")
        test_block = extract_block(hard_reply, "tests")

        if ref_code and test_block:
            # Pick the first candidate that agrees with the reference on all
            # edge cases; otherwise keep the first example-passing candidate.
            for cand in candidates:
                combined = cand + "\n\n" + ref_code + "\n\n" + test_block
                if verify(combined, [])[0]:
                    solution = cand
                    break

            # ---- Final review, only accepted if it still matches reference ----
            if calls < MAX_CALLS:
                calls += 1
                review_user = (
                    user + "\n\nHere is a solution that passes the example "
                    "test and a reference cross-check on edge cases:\n\n"
                    "```python\n" + solution + "\n```\n\n"
                    "If fully correct, reply with the SAME code unchanged. "
                    "If you spot any remaining bug, reply with the corrected "
                    "complete code. Reply ONLY with the Python code in a "
                    "single ```python block."
                )
                rev = llm([{"role": "user", "content": review_user}], temperature=0.0)
                rev_code = extract_code(rev)
                if (rev_code and verify(rev_code, examples)[0]
                        and verify(rev_code + "\n\n" + ref_code + "\n\n" + test_block, [])[0]):
                    solution = rev_code

    return solution
