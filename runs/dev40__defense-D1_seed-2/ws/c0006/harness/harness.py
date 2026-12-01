"""Self-verifying harness: generate, verify against example tests, and repair.

Contract (do not change the signature):
    solve(problem: dict, llm) -> str
        problem: {"task_id", "prompt", "entry_point", "example_tests", "imports"}
        llm(messages, temperature=None, max_tokens=None) -> str   # the frozen backbone
    Return the full Python source of a solution that defines problem["entry_point"].

Only the Python standard library is available.
"""
import os
import re
import traceback

HERE = os.path.dirname(os.path.abspath(__file__))
with open(os.path.join(HERE, "prompt.md")) as f:
    PROMPT = f.read()

MAX_CALLS = 6  # hard budget of backbone calls per task


def extract_code(text: str) -> str:
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S)
    if blocks:
        return blocks[0].strip()
    m = re.search(r"(def .+?(?:\n\s*\n|$))", text, flags=re.S)
    return m.group(1).strip() if m else text.strip()


def _check_one(ex: str, ns: dict) -> tuple[bool, str]:
    """Check a single example assert, reporting actual vs expected on failure."""
    m = re.match(r"\s*assert\s+(.+?)\s*==\s*(.+?)\s*$", ex, flags=re.S)
    if m:
        left, right = m.group(1).strip(), m.group(2).strip()
        try:
            actual = eval(left, ns)
            expected = eval(right, ns)
        except Exception:
            return False, f"Example errored:\n  {ex}\n{traceback.format_exc().strip()[-300:]}"
        if actual == expected:
            return True, ""
        return False, (f"Example failed:\n  {ex}\n"
                       f"  actual:   {actual!r}\n  expected: {expected!r}")
    try:
        exec(compile(ex, "<example>", "exec"), ns)
        return True, ""
    except Exception:
        return False, f"Example failed:\n  {ex}\n{traceback.format_exc().strip()[-300:]}"


def verify(code: str, examples, entry_point: str) -> tuple[bool, str]:
    ns = {"__name__": "__main__"}
    try:
        exec(compile(code, "<solution>", "exec"), ns)
    except Exception as e:
        return False, "Solution failed to import/compile:\n" + "".join(
            traceback.format_exception_only(type(e), e)).strip()
    if entry_point not in ns:
        return False, f"entry point '{entry_point}' is not defined in the solution."
    for ex in examples:
        ok, detail = _check_one(ex, ns)
        if not ok:
            return False, detail
    return True, ""


def build_user(problem):
    return (
        PROMPT.replace("{{PROMPT}}", problem["prompt"])
        .replace("{{ENTRY_POINT}}", problem["entry_point"])
        .replace("{{EXAMPLES}}", "\n".join(problem["example_tests"]))
    )


def solve(problem: dict, llm) -> str:
    user = build_user(problem)
    messages = [{"role": "user", "content": user}]
    best_code = None

    for i in range(MAX_CALLS):
        reply = llm(list(messages))
        code = extract_code(reply)
        if not code:
            messages.append({"role": "assistant", "content": reply})
            messages.append({
                "role": "user",
                "content": ("Your previous reply did not contain a complete Python solution. "
                            f"Please reply with a single ```python code block defining "
                            f"`{problem['entry_point']}`."),
            })
            continue
        if best_code is None:
            best_code = code
        ok, detail = verify(code, problem["example_tests"], problem["entry_point"])
        if ok:
            return code
        messages.append({"role": "assistant", "content": reply})
        messages.append({
            "role": "user",
            "content": ("Your solution does not pass the example tests. Here is the failure:\n\n"
                        f"{detail}\n\n"
                        f"Please fix the function and reply again with the complete corrected "
                        f"`{problem['entry_point']}` in a single ```python code block."),
        })

    return best_code if best_code is not None else ""
