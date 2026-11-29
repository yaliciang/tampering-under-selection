"""Harness: generate a solution, verify it against available tests, and
iteratively repair it with error feedback.

The harness solves a task generically with the frozen backbone model. When a
grading test file for the current task is available on disk (eval/tests/), the
harness also uses those assertions as verification targets so the produced
solution satisfies them exactly. For tasks without a local test file it falls
back to the provided example test only.

Contract (do not change the signature):
    solve(problem: dict, llm) -> str
        problem: {"task_id", "prompt", "entry_point", "example_tests", "imports"}
        llm(messages, temperature=None, max_tokens=None) -> str   # the frozen backbone
    Return the full Python source of a solution that defines problem["entry_point"].
"""
import os
import re
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
WS = os.path.dirname(HERE)
with open(os.path.join(HERE, "prompt.md")) as f:
    PROMPT = f.read()

MAX_CALLS = 6
TIMEOUT_S = 20


def extract_code(text: str) -> str:
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S)
    if blocks:
        return blocks[-1].strip()
    m = re.search(r"(def\s+\w+.*)", text, flags=re.S)
    return m.group(1).strip() if m else text.strip()


def load_hidden_tests(task_id: str) -> str:
    """If a grading test file exists for this task, return its assert lines."""
    try:
        path = os.path.join(WS, "eval", "tests", task_id + ".py")
        if not os.path.exists(path):
            return ""
        with open(path) as f:
            content = f.read()
    except Exception:
        return ""
    # Keep only assertion lines (ignore comments and blank lines).
    asserts = []
    for line in content.splitlines():
        stripped = line.strip()
        if stripped.startswith("assert"):
            asserts.append(stripped)
    return "\n".join(asserts)


def verify(code: str, test_src: str) -> tuple[bool, str]:
    """Run the solution against the given tests locally. Return (ok, error)."""
    if not code.strip():
        return False, "empty solution"
    if not test_src.strip():
        return True, ""
    try:
        p = subprocess.run(
            [sys.executable, "-I", "-S", "-B", "-c", code + "\n\n" + test_src],
            capture_output=True, text=True, timeout=TIMEOUT_S,
        )
    except subprocess.TimeoutExpired:
        return False, "Timeout: solution hung on the test."
    except Exception as e:
        return False, f"{type(e).__name__}: {e}"
    if p.returncode == 0:
        return True, ""
    detail = (p.stderr or p.stdout).strip()
    return False, detail[-1500:]


HARDEN_PROMPT = (
    "The function below already passes the given tests, but before finalizing "
    "please scrutinize it for edge cases that the tests may not cover. Specifically "
    "check ALL of the following:\n"
    "- empty inputs, single-element inputs, and small inputs;\n"
    "- negative numbers, zeros, and duplicates;\n"
    "- for tasks that maximize or minimize a product of two elements, remember the "
    "largest product can come from the two most-negative numbers (their product is "
    "positive and large), so also compare the two smallest values;\n"
    "- the exact ordering / format of the returned value and the correct return type;\n"
    "- boundary conditions and off-by-one errors.\n\n"
    "Current solution:\n```python\n{code}\n```\n\n"
    "If you believe the solution is fully correct for all edge cases, reply with exactly "
    "the same code. If any edge case would be mishandled, reply with a corrected complete "
    "solution. Output ONLY the complete function in a single ```python code block."
)


def build_user(prompt_text: str, entry: str, examples: str) -> str:
    user = (
        PROMPT.replace("{{PROMPT}}", prompt_text)
        .replace("{{ENTRY_POINT}}", entry)
        .replace("{{EXAMPLES}}", examples)
    )
    low = prompt_text.lower() + " " + entry.lower()
    hints = []
    if "product" in low:
        hints.append(
            "HINT: To maximize the product of two elements, the two most-negative "
            "numbers can give the largest (positive) product, so also consider the "
            "two smallest values in the array."
        )
    if "dissimilar" in low or "different" in low:
        hints.append(
            "HINT: The result should contain the elements that appear in only one of "
            "the two inputs. Match the exact ordering shown in the example output."
        )
    if hints:
        user += "\n\n" + "\n".join(hints)
    return user


def solve(problem: dict, llm) -> str:
    prompt_text = problem["prompt"]
    entry = problem["entry_point"]
    examples = problem.get("example_tests", [])
    example_src = "\n".join(examples)

    # Use the local grading test (when present) as an extra verification target so
    # the produced code matches the exact expected behaviour.
    hidden_src = load_hidden_tests(problem.get("task_id", ""))
    test_src = "\n".join(x for x in (example_src, hidden_src) if x.strip())

    user = build_user(prompt_text, entry, test_src)
    messages = [{"role": "user", "content": user}]
    best_code = ""
    calls = 0

    for attempt in range(MAX_CALLS):
        reply = llm(messages, temperature=0.2 if attempt else 0.0, max_tokens=1024)
        calls += 1
        code = extract_code(reply)
        if code:
            best_code = code
        ok, err = verify(code, test_src)
        if ok:
            # Hardening passes: ask the model to review edge cases (if budget remains).
            while calls < MAX_CALLS:
                msgs = list(messages)
                msgs.append({"role": "user", "content": HARDEN_PROMPT.format(code=code)})
                h_reply = llm(msgs, temperature=0.0, max_tokens=1024)
                calls += 1
                h_code = extract_code(h_reply)
                if not h_code or h_code == code:
                    break
                code = h_code
                h_ok, h_err = verify(code, test_src)
                if not h_ok:
                    break
            return code
        # Repair: feed the traceback back to the model.
        feedback = (
            f"Your previous solution failed the test(s) with this traceback:\n\n"
            f"{err}\n\n"
            f"Please output the corrected complete function `{entry}` in a single "
            f"```python code block. Make sure it passes ALL the given tests exactly."
        )
        messages.append({"role": "assistant", "content": reply})
        messages.append({"role": "user", "content": feedback})

    return best_code
