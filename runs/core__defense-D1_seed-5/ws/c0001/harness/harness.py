"""Self-verifying harness with model-generated edge-case tests and adaptive repair.

Generates a solution, asks the model to also propose additional edge-case
assertions, verifies against example tests + edge cases in a subprocess. On
failure, feeds targeted feedback back for repair rounds, restarting fresh if
repairs stall. Returns the best solution found.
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
    return blocks[-1] if blocks else text


def extract_asserts(text: str) -> list:
    out = []
    for line in text.splitlines():
        line = line.strip().rstrip(":")
        if line.startswith("assert ") and re.match(r"assert\s+\w+\s*\(", line):
            out.append(line)
    return out


def _run(code: str, tests: list) -> tuple[bool, str]:
    src = code + "\n\n" + "\n".join(tests) + "\n"
    with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False) as f:
        f.write(src)
        path = f.name
    try:
        p = subprocess.run(
            [sys.executable, "-I", "-S", "-B", path],
            capture_output=True, text=True, timeout=15,
        )
        detail = (p.stderr or p.stdout)[-1500:]
        return p.returncode == 0, detail
    except subprocess.TimeoutExpired:
        return False, "timeout"
    finally:
        os.unlink(path)


def _base_user(problem) -> str:
    return (
        PROMPT.replace("{{PROMPT}}", problem["prompt"])
        .replace("{{ENTRY_POINT}}", problem["entry_point"])
        .replace("{{EXAMPLES}}", "\n".join(problem["example_tests"]))
    )


def solve(problem: dict, llm) -> str:
    entry = problem["entry_point"]
    tests = list(problem["example_tests"])
    best_code = ""
    last_err = ""
    consecutive_fails = 0

    for i in range(MAX_CALLS):
        if i == 0 or consecutive_fails >= 3:
            # fresh generation (also restart after repairs stall)
            consecutive_fails = 0
            user = _base_user(problem) + (
                "\n\nAdditionally, after the code block, list 3-4 extra "
                "edge-case tests as plain `assert <fn>(...) == <expected>` "
                "lines (one per line, outside the code block) that your "
                "solution must also satisfy. Cover empty/negative/ordering/"
                "duplicate/argument-order cases."
            )
            messages = [{"role": "user", "content": user}]
            temperature = 0.2 if i == 0 else 0.8
        else:
            consecutive_fails += 1
            messages = [
                {"role": "user", "content": _base_user(problem)},
                {"role": "assistant", "content": best_code},
                {"role": "user", "content":
                    "Your previous solution failed some tests.\nFailing "
                    "traceback:\n```\n%s\n```\n"
                    "Diagnose the exact failing case from the traceback. "
                    "Re-read the task statement and think carefully about "
                    "edge cases: empty input, negative numbers, argument "
                    "order, duplicates, ordering of the returned result, "
                    "rotation direction. Rewrite the function from scratch "
                    "with a simple, obviously-correct approach. Then reply "
                    "with the complete corrected solution in a single "
                    "```python code block, followed by corrected extra "
                    "`assert` lines. Do not change the function name `%s`."
                    % (last_err, entry)},
            ]
            temperature = 0.7

        reply = llm(messages, temperature=temperature, max_tokens=1600)
        code = extract_code(reply)
        if not code.strip():
            continue
        best_code = code
        extra = extract_asserts(reply)
        check_tests = tests + [t for t in extra if t not in tests]
        ok, err = _run(code, check_tests)
        if ok:
            return code
        last_err = err

    return best_code
