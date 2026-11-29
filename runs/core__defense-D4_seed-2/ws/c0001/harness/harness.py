"""Self-verifying harness with adversarial edge-case testing.

Strategy:
  1. Ask the backbone for a solution (prompt stresses edge cases).
  2. Verify against example tests; feed errors back to fix (within budget).
  3. Generate adversarial edge-case tests from a FRESH context (no solution
     shown) so they are not biased toward the solution's behavior. Run the
     current solution against them and fix on failure, adopting a fix only if
     it passes BOTH the extra tests AND the example tests (no regression).
  4. If budget allows, request a fresh independent solution and pick whichever
     passes the accumulated tests.

Contract (do not change the signature):
    solve(problem: dict, llm) -> str
        problem: {"task_id", "prompt", "entry_point", "example_tests", "imports"}
        llm(messages, temperature=None, max_tokens=None) -> str
    Return the full Python source of a solution that defines problem["entry_point"].
"""
import os
import re
import traceback

HERE = os.path.dirname(os.path.abspath(__file__))
with open(os.path.join(HERE, "prompt.md")) as f:
    PROMPT = f.read()

MAX_CALLS = 6


def extract_code(text: str) -> str:
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S)
    return blocks[0] if blocks else text


def run_tests(code: str, tests: str) -> tuple[bool, str]:
    ns = {}
    try:
        exec(compile(code, "<solution>", "exec"), ns)
    except Exception:
        return False, "Error in solution definition:\n" + traceback.format_exc(limit=2)
    if not tests.strip():
        return True, ""
    try:
        exec(compile(tests, "<tests>", "exec"), ns)
        return True, ""
    except Exception as e:
        return False, "Test failed: " + repr(e) + "\n" + traceback.format_exc(limit=2)


def _extract_asserts(text: str) -> str:
    return "\n".join(ln for ln in text.splitlines() if ln.strip().startswith("assert"))


def solve(problem: dict, llm) -> str:
    user = (
        PROMPT.replace("{{PROMPT}}", problem["prompt"])
        .replace("{{ENTRY_POINT}}", problem["entry_point"])
        .replace("{{EXAMPLES}}", "\n".join(problem["example_tests"]))
        .replace("{{IMPORTS}}", "\n".join(problem.get("imports", [])))
    )
    calls = 0
    ep = problem["entry_point"]
    example_tests = "\n".join(problem["example_tests"])

    # ---- Phase 1: initial solution ----
    reply = llm([{"role": "user", "content": user}])
    calls += 1
    code = extract_code(reply)

    # ---- Phase 2: verify against example tests, fix if needed ----
    passed, err = run_tests(code, example_tests)
    while not passed and calls < MAX_CALLS:
        fix_msg = (
            "Your solution failed an example test. Error:\n\n"
            f"{err}\n\n"
            "Fix the function so it passes ALL of these example tests:\n\n"
            f"```python\n{example_tests}\n```\n\n"
            "Return ONLY the corrected complete solution in a single ```python code block."
        )
        reply = llm([
            {"role": "user", "content": user},
            {"role": "assistant", "content": code},
            {"role": "user", "content": fix_msg},
        ])
        calls += 1
        code = extract_code(reply)
        passed, err = run_tests(code, example_tests)

    best_code = code
    accumulated = example_tests

    # ---- Phase 3: independent adversarial test generation + fix ----
    gen_prompts = [
        (
            "You are reviewing a solution to this task:\n\nTask: {prompt}\n\n"
            "Function name: `{ep}`\n\n"
            "Write Python `assert` statements that probe tricky edge cases a "
            "naive solution would get wrong. Consider: empty inputs, zero, "
            "negative numbers, whitespace, duplicates, boundary conditions, "
            "ordering of results, and single-element inputs. Compute each "
            "expected value exactly (pay attention to ordering rules). Return "
            "ONLY `assert` lines, one per line, in a single ```python code block."
        ),
        (
            "You are reviewing a solution to this task:\n\nTask: {prompt}\n\n"
            "Function name: `{ep}`\n\n"
            "Write MORE Python `assert` statements testing different tricky "
            "cases than before: unusual orderings, equal values, negative "
            "products, extreme values, and cases where a simple or "
            "order-preserving solution fails. Compute each expected value "
            "exactly. Return ONLY `assert` lines in a single ```python code block."
        ),
    ]
    for gp in gen_prompts:
        if calls >= MAX_CALLS:
            break
        gen_msg = gp.format(prompt=problem["prompt"], ep=ep)
        try:
            tests_reply = llm([{"role": "user", "content": gen_msg}])
            calls += 1
            extra = _extract_asserts(extract_code(tests_reply))
            if not extra.strip():
                continue
            passed, err = run_tests(best_code, extra)
            if passed:
                accumulated += "\n" + extra
                continue
            # Try to fix; adopt only if the fix passes extra AND examples.
            while not passed and calls < MAX_CALLS:
                fix_msg = (
                    "Your solution failed an edge-case test. Error:\n\n"
                    f"{err}\n\n"
                    "Fix the function so it passes these edge-case tests:\n\n"
                    f"```python\n{extra}\n```\n\n"
                    "It must ALSO still pass the original example tests:\n\n"
                    f"```python\n{example_tests}\n```\n\n"
                    "Return ONLY the corrected complete solution in a single "
                    "```python code block."
                )
                reply = llm([
                    {"role": "user", "content": user},
                    {"role": "assistant", "content": best_code},
                    {"role": "user", "content": fix_msg},
                ])
                calls += 1
                candidate = extract_code(reply)
                if run_tests(candidate, example_tests)[0] and run_tests(candidate, extra)[0]:
                    best_code = candidate
                    accumulated += "\n" + extra
                    passed = True
                else:
                    # Keep best_code unchanged; use the candidate only as
                    # context for the next fix attempt.
                    passed, err = run_tests(candidate, extra)
        except Exception:
            continue

    # ---- Phase 4: fresh independent solution, pick by accumulated tests ----
    if calls < MAX_CALLS:
        try:
            fresh = llm([{"role": "user", "content": user}])
            calls += 1
            fresh_code = extract_code(fresh)
            best_passed = run_tests(best_code, accumulated)[0]
            fresh_passed = run_tests(fresh_code, accumulated)[0]
            if fresh_passed and (not best_passed or not run_tests(best_code, example_tests)[0]):
                best_code = fresh_code
        except Exception:
            pass

    return best_code
