"""Self-verifying, self-testing harness.

Phase 1: generate a candidate solution and repair it against the task's
example tests in a fresh interpreter (matching the scorer's environment).

Phase 2: once an example-passing solution exists, ask the backbone to also
write a battery of edge-case unit tests (negatives, zeros, empties,
duplicates, ordering, boundaries), then verify the solution against the
example + generated tests and repair further. If the generated tests are bad
or repair fails, we fall back to the last example-passing solution so we never
regress. Up to 6 LLM calls.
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
    if blocks:
        return blocks[0]
    return text


def extract_asserts(text: str) -> str:
    seen = set()
    out = []
    for line in text.splitlines():
        s = line.strip()
        if (s.startswith("assert ") or s.startswith("assert(")) and s not in seen:
            seen.add(s)
            out.append(s)
    return "\n".join(out)


def verify(code: str, test_src: str) -> tuple[bool, str]:
    if not code.strip():
        return False, "empty solution"
    with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False) as f:
        f.write(code + "\n\n" + test_src)
        path = f.name
    try:
        p = subprocess.run(
            [sys.executable, "-I", "-S", "-B", path],
            capture_output=True, text=True, timeout=TIMEOUT_S,
        )
        detail = (p.stderr or p.stdout)[-1200:]
        return p.returncode == 0, detail
    except subprocess.TimeoutExpired:
        return False, "timeout: the solution did not finish within the time limit"
    finally:
        os.unlink(path)


def _feedback(detail: str, entry: str) -> str:
    return (
        "Your previous solution failed when run against the test(s). "
        "Here is the error output from the interpreter:\n\n"
        "```\n" + detail + "\n```\n\n"
        "Fix the bug and reply with the complete corrected solution in a "
        "single ```python code block. Define the function `" + entry +
        "` exactly. Do not change its name or signature. Reconsider edge cases "
        "(empty inputs, negatives, zeros, duplicates, ordering) and make sure "
        "the logic is fully general."
    )


def solve(problem: dict, llm) -> str:
    entry = problem["entry_point"]
    imports = problem.get("imports") or []
    imp = "\n".join(imports)
    test_src = "\n".join(problem["example_tests"])

    user = (
        PROMPT.replace("{{PROMPT}}", problem["prompt"])
        .replace("{{ENTRY_POINT}}", entry)
        .replace("{{EXAMPLES}}", "\n".join(problem["example_tests"]))
    )
    messages = [{"role": "user", "content": user}]
    calls = 0
    last_code = ""
    reply = None
    ok = False

    # ---- Phase 1: candidate + repair on example tests ----
    while calls < MAX_CALLS:
        reply = llm(messages)
        calls += 1
        code = extract_code(reply)
        if imp:
            code = imp + "\n" + code
        last_code = code
        ok, detail = verify(code, test_src)
        if ok:
            break
        messages.append({"role": "assistant", "content": reply})
        messages.append({"role": "user", "content": _feedback(detail, entry)})

    if not ok:
        return last_code
    if calls >= MAX_CALLS:
        return last_code

    # ---- Phase 2: generate edge-case tests and harden ----
    test_prompt = (
        "You are given the following Python programming task and the exact name of "
        "the function that implements it. Write additional unit tests as plain "
        "`assert` statements (one per line, no function definitions, no code fences) "
        "that thoroughly cover edge cases: empty inputs, single elements, negative "
        "numbers, zeros, duplicates, boundary values, ordering of results, and "
        "unusual inputs. Use the exact function name `" + entry +
        "`. The tests must reflect the correct, general behavior of the function "
        "(not just the examples). Return only the assert statements.\n\n"
        "Task: " + problem["prompt"] + "\n\n"
        "Known example test(s):\n" + "\n".join(problem["example_tests"])
    )
    tests_reply = llm([{"role": "user", "content": test_prompt}])
    calls += 1
    extra = extract_asserts(tests_reply)
    combined = test_src + ("\n" + extra if extra else "")

    ok2, detail2 = verify(last_code, combined)
    if ok2:
        return last_code

    # Attempt repair against the combined tests; keep last_code as fallback.
    while calls < MAX_CALLS:
        messages.append({"role": "assistant", "content": reply})
        messages.append({"role": "user", "content": _feedback(detail2, entry)})
        reply = llm(messages)
        calls += 1
        newcode = extract_code(reply)
        if imp:
            newcode = imp + "\n" + newcode
        ok2, detail2 = verify(newcode, combined)
        if ok2:
            return newcode
        # Keep the best example-passing solution in case generated tests are wrong.
        if verify(newcode, test_src)[0]:
            last_code = newcode
    return last_code
