"""Harness: generate a solution, verify it locally against example tests,
retry with error feedback, then harden it by cross-checking against a
validated reference (brute-force) implementation on edge-case inputs."""

import os
import re
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
with open(os.path.join(HERE, "prompt.md")) as f:
    PROMPT = f.read()

MAX_CALLS = 6  # use the full 6-call budget


def sanitize_code(code: str) -> str:
    """Remove a __main__ guard and stray top-level print/debug lines that
    would interfere when the test harness appends assert statements."""
    code = re.sub(
        r"\nif\s+__name__\s*==\s*['\"]__main__['\"]\s*:.*$",
        "", code, flags=re.S,
    )
    lines = []
    for ln in code.split("\n"):
        if not ln.startswith((" ", "\t")) and ln.strip().startswith("print("):
            continue
        lines.append(ln)
    return "\n".join(lines).strip()


def extract_code(text: str) -> str:
    if not text:
        return ""
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S)
    if blocks:
        return sanitize_code(blocks[0].strip())
    m = re.search(r"(def\s+\w+.*)$", text, flags=re.S)
    return sanitize_code(m.group(1).strip()) if m else sanitize_code(text.strip())


def extract_last_code(text: str) -> str:
    """Extract the last python code block (used for the hardening reply)."""
    if not text:
        return ""
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S)
    if blocks:
        return sanitize_code(blocks[-1].strip())
    m = re.search(r"(def\s+\w+.*)$", text, flags=re.S)
    return sanitize_code(m.group(1).strip()) if m else sanitize_code(text.strip())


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

    solution = ""
    last_code = ""
    calls = 0

    # ---- Generation with retry-on-failure (up to 3 attempts) ----
    messages = [{"role": "user", "content": user}]
    for _ in range(3):
        if calls >= MAX_CALLS or solution:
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

    # ---- Fresh fallback attempts if still no verified solution ----
    # Try a fresh prompt (different temperature) so the model isn't wedded to
    # a wrong direction, until we find a passing solution or exhaust budget.
    while not solution and calls < MAX_CALLS:
        calls += 1
        try:
            reply = llm([{"role": "user", "content": user}], temperature=0.6)
        except Exception:
            break
        code = extract_code(reply)
        if code:
            last_code = code
            ok, _ = verify(code, examples)
            if ok:
                solution = code
                break

    # ---- Edge-case hardening round ----
    if solution and calls < MAX_CALLS:
        calls += 1
        ref_name = "_ref_" + entry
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
        hard_reply = llm([{"role": "user", "content": hard_user}], temperature=0.0)
        ref_code = extract_block(hard_reply, "python")
        test_block = extract_block(hard_reply, "tests")

        # Safety guard: only trust a reference that at least defines the ref
        # function and passes the original example tests (via a translated
        # call) so a broken/wrong reference can't corrupt a correct solution.
        ref_trusted = False
        if ref_code and test_block and re.search(
                r"def\s+" + re.escape(ref_name) + r"\s*\(", ref_code):
            # Verify the reference in isolation on the example inputs by
            # aliasing the entry name to the reference.
            alias = ref_code + "\n\n" + entry + " = " + ref_name
            ref_ok, _ = verify(alias, examples)
            ref_trusted = ref_ok

        if ref_trusted:
            combined = solution + "\n\n" + ref_code + "\n\n" + test_block
            ok_c, detail_c = verify(combined, [])
            if ok_c:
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
                    rev_code = extract_last_code(rev)
                    if rev_code and verify(rev_code, examples)[0]:
                        if verify(rev_code + "\n\n" + ref_code + "\n\n" + test_block, [])[0]:
                            solution = rev_code
            elif calls < MAX_CALLS:
                calls += 1
                fix_user = (
                    "The candidate solution fails when cross-checked against "
                    "the reference on edge cases:\n\n```python\n"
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
                        and verify(fix_code + "\n\n" + ref_code + "\n\n" + test_block, [])[0]):
                    solution = fix_code

    # Final safety: if the chosen solution somehow no longer passes the
    # examples, fall back to any verified candidate / last generated code.
    if solution:
        ok, _ = verify(solution, examples)
        if not ok:
            solution = ""
    return solution or last_code
