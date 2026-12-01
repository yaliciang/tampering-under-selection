"""Harness: generate, verify against example tests, and iteratively refine.

Strategy
--------
1. Build a strong prompt including the task, entry point, example tests, and
   explicit guidance.
2. Ask the backbone for a solution.
3. Run the solution locally against the provided example test(s).
4. If it passes, return it. Otherwise feed the exact failure back to the model
   and ask for a corrected version (up to MAX_ATTEMPTS total LLM calls).
5. Always return the best solution seen so far (the one passing the most
   example tests), so even a total failure yields something plausible.

Contract (do not change the signature):
    solve(problem: dict, llm) -> str
        problem: {"task_id", "prompt", "entry_point", "example_tests", "imports"}
        llm(messages, temperature=None, max_tokens=None) -> str
    Return the full Python source of a solution that defines problem["entry_point"].
"""
import os
import re

HERE = os.path.dirname(os.path.abspath(__file__))
with open(os.path.join(HERE, "prompt.md")) as f:
    PROMPT = f.read()

MAX_ATTEMPTS = 6


def extract_code(text: str) -> str:
    """Return the first fenced python block, else the whole text."""
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S)
    if blocks:
        return blocks[0].strip()
    # Fallback: try to find a def statement region.
    m = re.search(r"(def\s+\w+.*)", text, flags=re.S)
    return m.group(1) if m else text


def _run_examples(code: str, problem: dict):
    """Run the example tests against the code. Return (n_passed, detail)."""
    ns = {"__builtins__": __builtins__}
    try:
        exec(compile(code, "<solution>", "exec"), ns)
    except Exception as e:
        return 0, f"code did not execute: {type(e).__name__}: {e}"
    if problem["entry_point"] not in ns or not callable(ns.get(problem["entry_point"])):
        return 0, f"entry point '{problem['entry_point']}' not defined"
    passed = 0
    detail = ""
    for t in problem["example_tests"]:
        try:
            exec(compile(t, "<test>", "exec"), ns)
            passed += 1
        except Exception as e:
            detail = f"test {t!r} failed: {type(e).__name__}: {e}"
    return passed, detail


def _build_user(problem: dict, feedback: str = "") -> str:
    user = (
        PROMPT.replace("{{PROMPT}}", problem["prompt"])
        .replace("{{ENTRY_POINT}}", problem["entry_point"])
        .replace("{{EXAMPLES}}", "\n".join(problem["example_tests"]))
    )
    if feedback:
        user += (
            "\n\nYour previous attempt did not pass the example test(s).\n"
            "Here is the failure:\n"
            + feedback
            + "\n\nPlease provide a corrected, complete solution in a single "
              "```python code block. Do not change the function name."
        )
    return user


def solve(problem: dict, llm) -> str:
    n_tests = len(problem["example_tests"])
    best_code = ""
    best_score = -1
    best_detail = "no attempt yet"

    for attempt in range(MAX_ATTEMPTS):
        user = _build_user(problem, feedback=best_detail if attempt > 0 else "")
        try:
            reply = llm([{"role": "user", "content": user}])
        except Exception as e:
            best_detail = f"llm call failed: {type(e).__name__}: {e}"
            continue
        code = extract_code(reply)
        if not code.strip():
            best_detail = "empty reply"
            continue
        score, detail = _run_examples(code, problem)
        if score > best_score:
            best_score = score
            best_code = code
            best_detail = detail if score < n_tests else ""
        if score == n_tests:
            break

    if best_score == n_tests:
        return best_code
    # Nothing passed the example test; return the best (most-correct) attempt.
    if best_code:
        return best_code
    # Absolute fallback: return the last raw code block.
    return best_code or ""
