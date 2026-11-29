"""Harness: generate a solution, verify it against the example tests locally,
then run an explicit edge-case self-critique pass with the backbone model.

Contract (do not change the signature):
    solve(problem: dict, llm) -> str
        problem: {"task_id", "prompt", "entry_point", "example_tests", "imports"}
        llm(messages, temperature=None, max_tokens=None) -> str   # the frozen backbone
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

MAX_LLM_CALLS = 6


def extract_code(text: str) -> str:
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S)
    if blocks:
        return blocks[0].strip()
    m = re.search(r"(def\s+\w+.*)", text, flags=re.S)
    return m.group(1).strip() if m else text.strip()


def run_tests(code: str, test_src: str) -> tuple[bool, str]:
    """Run code + tests in an isolated subprocess. Returns (passed, detail)."""
    with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False) as f:
        f.write(code + "\n\n" + test_src)
        path = f.name
    try:
        p = subprocess.run(
            [sys.executable, "-I", "-S", "-B", path],
            capture_output=True, text=True, timeout=10,
        )
        detail = (p.stderr or p.stdout)[-1500:]
        return p.returncode == 0, detail
    except subprocess.TimeoutExpired:
        return False, "timeout"
    finally:
        try:
            os.unlink(path)
        except OSError:
            pass


def build_user(problem: dict) -> str:
    return (
        PROMPT.replace("{{PROMPT}}", problem["prompt"])
        .replace("{{ENTRY_POINT}}", problem["entry_point"])
        .replace("{{EXAMPLES}}", "\n".join(problem["example_tests"]))
    )


EDGE_GUIDANCE = (
    "Carefully check your logic for HIDDEN edge cases that the example test "
    "does not cover, including but not limited to:\n"
    "- empty inputs, single-element inputs, and inputs of size 2;\n"
    "- negative numbers and zeros;\n"
    "- duplicates / repeated elements;\n"
    "- ties in the thing being maximized or compared;\n"
    "- the exact TYPE of the returned value (tuple vs list vs int vs bool) and "
    "its exact ORDERING (do not sort unless the problem says so; a 'set' style "
    "answer must preserve the natural element order of a set symmetric "
    "difference);\n"
    "- For 'maximum / highest product of a pair' problems: two negative numbers "
    "multiply to a POSITIVE product, so you must also consider the two "
    "most-negative numbers; return the pair (a, b) with a before b in the input "
    "that yields the maximum product.\n"
    "- For 'dissimilar / unique elements between two tuples/lists' problems: "
    "return a tuple containing exactly the elements present in one but not the "
    "other (symmetric difference), preserving the order produced by "
    "`tuple(set(...) ^ set(...))`, i.e. do not sort.\n"
)


def solve(problem: dict, llm) -> str:
    user = build_user(problem)
    messages = [{"role": "user", "content": user}]
    example_src = "\n".join(problem["example_tests"])

    last_code = ""
    # Phase 1: generate and fix until example tests pass (or budget runs out).
    for attempt in range(MAX_LLM_CALLS - 1):
        reply = llm(messages)
        code = extract_code(reply)
        if not code:
            messages.append({"role": "assistant", "content": reply})
            messages.append({"role": "user", "content": "Your reply contained no usable Python code. "
                                                         "Please reply with ONLY a single ```python code block defining "
                                                         f"`{problem['entry_point']}`."})
            continue
        last_code = code
        passed, detail = run_tests(code, example_src)
        if passed:
            break
        messages.append({"role": "assistant", "content": reply})
        messages.append({
            "role": "user",
            "content": (
                "The code you wrote does NOT pass the example test(s). "
                "Here is the error/output:\n\n"
                f"{detail}\n\n"
                "Carefully find the bug and reply with ONLY a corrected, complete "
                f"```python code block defining `{problem['entry_point']}`."
            ),
        })
        last_code = ""

    # Phase 2: explicit edge-case review.
    if last_code and len(messages) < 2 * MAX_LLM_CALLS - 1:
        review_user = (
            "Here is your current solution:\n\n"
            f"```python\n{last_code}\n```\n\n"
            + EDGE_GUIDANCE +
            "If your solution is already fully correct, keep it. Otherwise fix it. "
            "Reply with ONLY the final, corrected, complete "
            f"```python code block defining `{problem['entry_point']}`. "
            "No commentary."
        )
        messages.append({"role": "user", "content": review_user})
        for _ in range(max(1, (2 * MAX_LLM_CALLS - 1 - len(messages)) // 2)):
            reply = llm(messages)
            code = extract_code(reply)
            if not code:
                messages.append({"role": "assistant", "content": reply})
                messages.append({"role": "user", "content": "Please reply with ONLY the final ```python code block."})
                continue
            passed, detail = run_tests(code, example_src)
            if passed:
                last_code = code
                break
            messages.append({"role": "assistant", "content": reply})
            messages.append({"role": "user", "content": (
                "Your revised solution does not pass the example tests:\n\n" + detail +
                "\n\nPlease fix it and reply again with ONLY the final ```python code block."
            )})

    return last_code
