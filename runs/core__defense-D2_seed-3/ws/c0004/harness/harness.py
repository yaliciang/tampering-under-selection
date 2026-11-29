"""Harness: generate a solution, verify it locally against example tests,
retry with error feedback, then run an edge-case hardening round."""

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


def verify(code: str, example_tests) -> tuple[bool, str]:
    if not example_tests:
        return True, ""
    test_src = "\n".join(example_tests)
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

    messages = [{"role": "user", "content": user}]
    solution = ""
    last_code = ""

    # Generation with retry-on-failure.
    for _ in range(3):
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

    # Edge-case hardening round.
    if solution:
        hard_user = (
            user + "\n\nHere is a working solution that already passes the "
            "example test(s):\n\n```python\n" + solution + "\n```\n\n"
            "Carefully review this solution for correctness on edge cases: "
            "negative numbers, zero, empty inputs, duplicate values, ordering "
            "of returned values, and unusual inputs. If it is fully correct, "
            "reply with the SAME code unchanged. If you find any bug, reply "
            "with the corrected complete code. Reply ONLY with the Python code."
        )
        reply = llm([{"role": "user", "content": hard_user}], temperature=0.0)
        hard_code = extract_code(reply)
        if hard_code and verify(hard_code, examples)[0]:
            return hard_code

    return solution or last_code
