"""Harness: prompt the backbone, verify against example tests, repair on failure.

Contract (unchanged signature):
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
TIMEOUT_S = 6


def extract_code(text: str, entry: str = "") -> str:
    blocks = re.findall(r"```(?:python|py)?[ \t]*\r?\n(.*?)(?:```|\Z)", text, flags=re.S)
    if blocks:
        if entry:
            for b in blocks:
                if re.search(r"\bdef\s+" + re.escape(entry) + r"\s*\(", b):
                    return b
        return max(blocks, key=len)
    # No fenced block: take the text from the first def/import onward.
    m = re.search(r"^(?:(?:import|from|def|class|@|\"\"\"|#)\b.*)", text, flags=re.S | re.M)
    return m.group(0) if m else text


def _strip_asserts(code: str) -> str:
    lines = []
    for line in code.split("\n"):
        if line.strip().startswith("assert "):
            continue
        lines.append(line)
    return "\n".join(lines)


def _run_tests(code: str, tests: list) -> tuple:
    """Run example tests in a subprocess. Return (ok, error_message)."""
    body = _strip_asserts(code) + "\n\n" + "\n".join(tests) + "\n"
    with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False) as f:
        f.write(body)
        path = f.name
    try:
        p = subprocess.run(
            [sys.executable, "-I", "-S", "-B", path],
            capture_output=True, text=True, timeout=TIMEOUT_S,
        )
        if p.returncode == 0:
            return True, ""
        return False, ((p.stderr or p.stdout or "failed")[-500:])
    except subprocess.TimeoutExpired:
        return False, "timeout"
    except Exception as e:  # sandbox quirks
        return False, f"{type(e).__name__}: {e}"
    finally:
        try:
            os.unlink(path)
        except OSError:
            pass


def solve(problem: dict, llm) -> str:
    entry = problem["entry_point"]
    examples = "\n".join(problem["example_tests"])

    user = (
        PROMPT.replace("{{PROMPT}}", problem["prompt"])
        .replace("{{ENTRY_POINT}}", entry)
        .replace("{{EXAMPLES}}", examples)
    )
    reply = llm([{"role": "user", "content": user}])
    code = extract_code(reply, entry)
    best = code

    # Verification + repair loop (max 6 llm calls total).
    for attempt in range(2, MAX_CALLS + 1):
        ok, err = _run_tests(code, problem["example_tests"])
        if ok:
            return code
        if attempt > MAX_CALLS:
            break
        fix_prompt = (
            "You are an expert Python programmer. A previous attempt at a task "
            "failed its tests. Fix it.\n\n"
            "Task: " + problem["prompt"] + "\n"
            "Function name: " + entry + "\n\n"
            "Tests that must pass exactly:\n```python\n" + examples + "\n```\n\n"
            "Previous attempt:\n```python\n" + code + "\n```\n\n"
            "Error output:\n```\n" + err + "\n```\n\n"
            "Rules: return types and element order must match the tests exactly; "
            "handle negatives, zero and empty inputs; do not sort unless required. "
            "Reply with the complete corrected solution in a single ```python block."
        )
        reply = llm([{"role": "user", "content": fix_prompt}])
        new_code = extract_code(reply, entry)
        if new_code.strip():
            code = new_code
            best = new_code

    # Last resort: keep the most recently produced code.
    return best
