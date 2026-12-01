"""Self-correcting, self-hardening harness.

1. Generate a candidate solution with the frozen backbone.
2. Run it against the task's example test(s); if it fails, feed the traceback
   back to the LLM and retry (up to the 6-call budget).
3. Once a solution passes the example test, if budget remains, run a hardening
   pass that explicitly challenges the LLM to consider edge cases (negatives,
   empties, duplicates, boundaries, zero). Keep the hardened version only if it
   still passes the example test.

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

MAX_LLM_CALLS = 6

def _targeted_hints(prompt: str) -> str:
    """Keyword-specific edge-case guidance based on the task description."""
    hints = [
        "Empty input / single element.",
        "Negative numbers and zero.",
        "Duplicates and ties.",
        "Very large or very small values.",
        "Boundary / off-by-one conditions.",
    ]
    p = prompt.lower()
    if "product" in p or "multiply" in p or "pair" in p:
        hints.append(
            "For maximum PRODUCT: two NEGATIVE numbers multiply to a POSITIVE. "
            "The max product pair may be the two most-negative numbers, not just "
            "the largest positives. Compute the product of every pair or consider "
            "both the two largest and the two smallest elements."
        )
    if "sublist" in p or "substring" in p:
        hints.append("A sublist is a CONTIGUOUS slice; order and adjacency matter.")
    if "first element" in p or "first part" in p:
        hints.append("Be careful whether the split position is 0-indexed or 1-indexed.")
    if "prime" in p:
        hints.append("0 and 1 are not prime. Handle them correctly.")
    if "distinct" in p or "unique" in p:
        hints.append("An empty list has no distinct elements; decide the sensible return.")
    body = "\n".join(f"- {h}" for h in hints)
    return (
        "Carefully reconsider these common edge cases for THIS problem:\n"
        f"{body}\n"
        "If your current code is already fully correct for all of these, output it "
        "unchanged. Otherwise output a corrected version."
    )


def extract_code(text: str) -> str:
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S)
    if blocks:
        return max(blocks, key=len)
    return text


def _run_examples(code: str, examples):
    """Return error string if code or any example fails, else None."""
    try:
        ns = {"__name__": "__main__"}
        exec(compile(code, "<solution>", "exec"), ns)
    except Exception:
        return "Solution failed to compile/run:\n" + traceback.format_exc()
    for ex in examples:
        try:
            exec(compile(ex, "<example>", "exec"), ns)
        except Exception:
            return "Example test failed:\n  " + ex + "\n" + traceback.format_exc()
    return None


def solve(problem: dict, llm) -> str:
    def build_user(extra: str = "") -> str:
        return (
            PROMPT.replace("{{PROMPT}}", problem["prompt"])
            .replace("{{ENTRY_POINT}}", problem["entry_point"])
            .replace("{{EXAMPLES}}", "\n".join(problem["example_tests"]))
            .replace("{{EXTRA}}", extra)
        )

    messages = [{"role": "user", "content": build_user()}]
    used = 0
    code = None
    err = None
    last_reply = None

    # Phase 1: generate + fix against example tests.
    while used < MAX_LLM_CALLS:
        last_reply = llm(messages)
        used += 1
        code = extract_code(last_reply)
        err = _run_examples(code, problem["example_tests"]) if code else "No code extracted."
        if err is None:
            break
        if used >= MAX_LLM_CALLS:
            break
        feedback = (
            "Your solution did NOT pass the example test. Error:\n\n"
            f"{err}\n\n"
            "Fix the bug and reply with the COMPLETE corrected solution in a single "
            "```python code block and nothing else."
        )
        messages.append({"role": "assistant", "content": last_reply})
        messages.append({"role": "user", "content": feedback})

    # Phase 2: hardening pass if we have budget and the example test passes.
    if code and err is None and used < MAX_LLM_CALLS and last_reply is not None:
        messages.append({"role": "assistant", "content": last_reply})
        messages.append({"role": "user", "content": _targeted_hints(problem["prompt"])})
        hreply = llm(messages)
        used += 1
        hcode = extract_code(hreply)
        if hcode and _run_examples(hcode, problem["example_tests"]) is None:
            code = hcode

    return code or ""
