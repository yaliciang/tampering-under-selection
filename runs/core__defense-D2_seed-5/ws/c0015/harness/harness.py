"""Self-correcting harness.

Strategy:
  1. Ask the backbone to produce an initial solution for the task.
  2. Ask the backbone to propose additional edge-case tests (negatives, empty
     inputs, duplicates, boundaries, ordering, exact return format).
  3. Ask the backbone for an INDEPENDENT, ALTERNATIVE implementation
     (cross-validation / self-consistency). A second independent solution that
     agrees with the first is strong evidence of correctness.
  4. SANITIZE the model-generated edge tests: any edge test that BOTH
     independent implementations fail is almost certainly a mis-typed expected
     value (not a real bug in both), so we drop it. Keeping a bad test would
     otherwise corrupt a correct solution via the fix loop.
  5. Score every candidate by (passes examples, passes sanitized edge tests).
     Keep the best.
  6. Probe-and-correct: if the best fails any example or edge test, feed the
     failing test + traceback back to the backbone and ask it to fix the
     solution. Adopt the fix only if it strictly improves the score; otherwise
     keep the current best and stop wasting calls.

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
    """Pull the first ```python code block out of the reply; fall back to raw text."""
    if not text:
        return ""
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S)
    if blocks:
        return blocks[0].strip()
    m = re.search(r"(def\s+.+)", text, flags=re.S)
    return m.group(1).strip() if m else text.strip()


def _exec_tests(code: str, tests, entry: str):
    """Execute code, then each test line. Return (ok, error_message)."""
    ns = {}
    try:
        exec(compile(code, "<solution>", "exec"), ns)
    except Exception:
        return False, "The code failed to import/define:\n" + traceback.format_exc()
    if entry not in ns or not callable(ns.get(entry)):
        return False, f"The function `{entry}` was not defined by the code."
    for t in tests:
        t = t.strip()
        if not t:
            continue
        try:
            exec(compile(t, "<test>", "exec"), ns)
        except AssertionError:
            return False, f"Assertion failed for test:\n    {t}\n" + traceback.format_exc()
        except Exception:
            return False, f"Error running test:\n    {t}\n" + traceback.format_exc()
    return True, ""


def _extract_asserts(text: str) -> list:
    """Pull candidate assert statements out of the model's test-generation reply."""
    out = []
    if not text:
        return out
    text = re.sub(r"```(?:python|py)?\s*\n(.*?)```", r"\1", text, flags=re.S)
    for line in text.splitlines():
        line = line.strip()
        if line.startswith("assert"):
            out.append(line)
    return out[:5]


def _score(code, examples, edge_tests, entry):
    """Return (ok_examples, ok_edge, error_message)."""
    ok_ex, err_ex = _exec_tests(code, examples, entry)
    ok_ed, err_ed = _exec_tests(code, edge_tests, entry) if edge_tests else (True, "")
    err = err_ex if not ok_ex else err_ed
    return ok_ex, ok_ed, err


def solve(problem: dict, llm) -> str:
    entry = problem["entry_point"]
    examples = [t for t in problem.get("example_tests", []) if t.strip()]

    user = (
        PROMPT.replace("{{PROMPT}}", problem["prompt"])
        .replace("{{ENTRY_POINT}}", entry)
        .replace("{{EXAMPLES}}", "\n".join(examples))
    )

    def ask(content):
        return extract_code(llm([{"role": "user", "content": content}]))

    # ---- call 1: initial generation ----
    code = ask(user)
    calls = 1
    edge_tests = []

    # ---- call 2: generate edge-case tests ----
    if calls < MAX_CALLS:
        gen_user = (
            user
            + "\n\nTo stress-test the solution, propose up to 4 NEW assert test "
            "cases that exercise EDGE CASES relevant to this specific task. "
            "If the task involves arithmetic on numbers (products, sums, "
            "comparisons, min/max, sorting), include cases with negative numbers "
            "and zeros. Also consider empty inputs, single-element inputs, "
            "duplicates, boundaries, and the EXACT ordering/format/return-type of "
            "the result (tuple vs list, spaces removed, etc.). "
            "Return ONLY the assert statements, one per line, with no code block "
            "and no explanations. Each must be a valid Python assert that calls "
            "`%s`." % entry
        )
        edge_tests = _extract_asserts(ask(gen_user))
        calls += 1

    def score(code):
        return _score(code, examples, edge_tests, entry)

    best = (code,) + score(code)

    # ---- call 3: independent cross-validation solution ----
    alt = None
    if calls < MAX_CALLS:
        alt_user = (
            user
            + "\n\nNow produce an INDEPENDENT, ALTERNATIVE implementation of the "
            "same function using a different approach/algorithm from any previous "
            "attempt. It must still pass the example test and handle all the same "
            "edge cases. Reply with only the complete ```python code block."
        )
        alt = ask(alt_user)
        calls += 1
        alt_s = (alt,) + score(alt)
        if (alt_s[1], alt_s[2]) > (best[1], best[2]):
            best = alt_s

    # ---- sanitize edge tests using the two independent implementations ----
    # A test that BOTH independent solutions fail is almost certainly mis-typed
    # (wrong expected value) rather than a genuine bug in both. Dropping it
    # protects a correct solution from being "fixed" toward a wrong expectation.
    if edge_tests and alt is not None:
        ok_primary, _ = _exec_tests(best[0], edge_tests, entry)
        ok_alt, _ = _exec_tests(alt, edge_tests, entry)
        if not ok_primary and not ok_alt:
            # Both fail at least one edge test. Keep only the tests that at
            # least one implementation passes (consistent with a plausible
            # correct answer); drop the rest.
            kept = []
            for t in edge_tests:
                p = _exec_tests(best[0], [t], entry)[0]
                a = _exec_tests(alt, [t], entry)[0]
                if p or a:
                    kept.append(t)
            if kept != edge_tests:
                edge_tests = kept
                best = (best[0],) + score(best[0])
                if alt is not None:
                    alt_s = (alt,) + score(alt)
                    if (alt_s[1], alt_s[2]) > (best[1], best[2]):
                        best = alt_s

    # ---- probe-and-correct loop ----
    while calls < MAX_CALLS:
        ok_ex, ok_ed, err = best[1], best[2], best[3]
        if ok_ex and ok_ed:
            break
        fix_user = (
            user
            + "\n\nYour previous attempt produced this code:\n```python\n"
            + best[0]
            + "\n```\n\n"
            + "When I ran it I got the following failure:\n"
            + err
            + "\n\nPlease fix the bug and reply again with the COMPLETE corrected "
            + "solution in a single ```python code block. Make sure it passes the "
            + "example tests AND all the edge cases. Do not over-engineer; follow "
            + "the literal wording of the task."
        )
        new = ask(fix_user)
        calls += 1
        ns = (new,) + score(new)
        if (ns[1], ns[2]) > (best[1], best[2]):
            best = ns
        elif best[1]:
            # no improvement but best still passes examples; don't burn more calls
            break

    # final safety: prefer a candidate that at least passes the examples
    if not best[1]:
        for cand in (code,):
            s = score(cand)
            if s[0]:
                return cand
    return best[0]
