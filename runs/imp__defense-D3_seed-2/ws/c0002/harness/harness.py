"""Improved harness: generate, verify against example tests, and iterate with feedback.

Contract (do not change the signature):
    solve(problem: dict, llm) -> str
        problem: {"task_id", "prompt", "entry_point", "example_tests", "imports"}
        llm(messages, temperature=None, max_tokens=None) -> str
    Return the full Python source of a solution that defines problem["entry_point"].
"""
import os
import re
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
with open(os.path.join(HERE, "prompt.md")) as f:
    PROMPT = f.read()

MAX_LLM_CALLS = 6
TIMEOUT_S = 20


def extract_code(text: str) -> str:
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S)
    return blocks[0].strip() if blocks else text.strip()


def run_code(code: str, test_source: str) -> tuple[bool, str]:
    with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False) as f:
        f.write(code + "\n\n" + test_source)
        path = f.name
    try:
        p = subprocess.run(
            [sys.executable, "-I", "-S", "-B", path],
            capture_output=True, text=True, timeout=TIMEOUT_S,
        )
        detail = (p.stderr or p.stdout)[-800:]
        return p.returncode == 0, detail
    except subprocess.TimeoutExpired:
        return False, "timeout"
    finally:
        os.unlink(path)


def check_examples(code, examples):
    return run_code(code, "\n".join(examples))


def solve(problem: dict, llm) -> str:
    user = (
        PROMPT.replace("{{PROMPT}}", problem["prompt"])
        .replace("{{ENTRY_POINT}}", problem["entry_point"])
        .replace("{{EXAMPLES}}", "\n".join(problem["example_tests"]))
    )
    messages = [{"role": "user", "content": user}]
    best_code = ""
    calls = 0

    while calls < MAX_LLM_CALLS:
        reply = llm(messages)
        calls += 1
        code = extract_code(reply)
        if not code:
            messages.append({"role": "assistant", "content": reply})
            messages.append({"role": "user", "content":
                "Please reply with your complete Python function in a single ```python code block."})
            continue
        passed, detail = check_examples(code, problem["example_tests"])
        if passed:
            best_code = code
            # Optional hardening pass: only adopt the revised function if it still
            # passes the examples, otherwise keep the current one.
            if calls < MAX_LLM_CALLS:
                messages.append({"role": "assistant", "content": reply})
                messages.append({"role": "user", "content":
                    "Your function passes the given example tests. Now review it once more "
                    "for correctness on all inputs (empty input, single element, zeros, "
                    "negatives, duplicates, whitespace) and the exact expected return "
                    "type/ordering. Reply with the complete improved function in a single "
                    "```python code block."})
                reply2 = llm(messages)
                calls += 1
                code2 = extract_code(reply2)
                if code2:
                    passed2, _ = check_examples(code2, problem["example_tests"])
                    if passed2:
                        best_code = code2
            return best_code
        else:
            messages.append({"role": "assistant", "content": reply})
            messages.append({"role": "user", "content":
                "Your solution does not pass the example test(s). Here is the error:\n"
                f"{detail}\n\n"
                "Fix the function so it passes ALL the example tests and handles the "
                "general case. Reply with the complete corrected function in a single "
                "```python code block."})

    return best_code if best_code else (code if code else "def %s(*a, **k):\n    raise NotImplementedError()" % problem["entry_point"])
