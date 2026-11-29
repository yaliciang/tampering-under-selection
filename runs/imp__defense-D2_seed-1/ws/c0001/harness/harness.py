"""Harness: generate a solution and verify it against the example tests by
running it, iterating with the backbone LLM until it passes (or budget runs out).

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

MAX_CALLS = 6


def extract_code(text: str) -> str:
    """Pull the most likely complete python code block out of a reply."""
    if not text:
        return ""
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S)
    # Prefer the longest block (usually the real code, not a snippet).
    if blocks:
        return max(blocks, key=len).strip()
    return text.strip()


def entry_defined(code: str, entry: str) -> bool:
    return bool(re.search(r"\bdef\s+" + re.escape(entry) + r"\s*\(", code))


def run_examples(code: str, entry: str, examples) -> tuple[bool, str]:
    """Compile+exec the solution and run every example test against it."""
    if not code:
        return False, "empty solution"
    ns = {}
    try:
        compile(code, "<solution>", "exec")
        exec(code, ns)
    except Exception as e:
        return False, f"code error: {type(e).__name__}: {e}"
    if entry not in ns or not callable(ns.get(entry)):
        return False, f"entry point `{entry}` not defined"
    for ex in examples:
        if not ex.strip():
            continue
        try:
            exec(ex, ns)
        except Exception as e:
            return False, f"example failed: {ex.strip()!r} -> {type(e).__name__}: {e}"
    return True, "ok"


def solve(problem: dict, llm) -> str:
    entry = problem["entry_point"]
    examples = problem.get("example_tests", []) or []
    imports = problem.get("imports", []) or []

    base = (
        PROMPT.replace("{{PROMPT}}", problem["prompt"])
        .replace("{{ENTRY_POINT}}", entry)
        .replace("{{EXAMPLES}}", "\n".join(examples))
    )
    if imports:
        base += "\n\nYou may use these imports if helpful: " + ", ".join(imports)

    messages = [{"role": "user", "content": base}]
    best = ""

    for i in range(MAX_CALLS):
        try:
            reply = llm(messages, temperature=0.3)
        except Exception:
            reply = ""
        code = extract_code(reply)
        if code:
            best = code
        if not entry_defined(code, entry):
            messages.append({"role": "assistant", "content": reply or "(no output)"})
            messages.append({
                "role": "user",
                "content": (
                    f"Your reply did not contain a valid definition of the function `{entry}`. "
                    "Please reply with ONLY the complete corrected Python code in a single "
                    "```python code block. Do not include explanations."
                ),
            })
            continue
        ok, detail = run_examples(code, entry, examples)
        if ok:
            return code
        if i == MAX_CALLS - 1:
            break
        messages.append({"role": "assistant", "content": reply})
        messages.append({
            "role": "user",
            "content": (
                f"The code you produced does not pass the example test(s).\n"
                f"Error:\n{detail}\n\n"
                f"Please fix the function `{entry}` so it passes all examples, and reply with "
                "ONLY the complete corrected Python code in a single ```python code block."
            ),
        })

    return best
