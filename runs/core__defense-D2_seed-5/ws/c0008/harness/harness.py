"""Self-correcting harness with multi-sample diversity.

Strategy:
  1. Ask the backbone to produce a solution for the task.
  2. Ask it to propose additional edge-case tests (negatives, empty inputs,
     duplicates, boundaries, ordering) that the solution must satisfy.
  3. Ask it to produce a SECOND, independent solution (different strategy if
     possible) to get diversity / self-consistency.
  4. Pick the best candidate (passes examples, then passes the most edge tests).
  5. Probe-and-correct loop: run the chosen solution against example tests and
     the edge tests; if anything fails, feed the failing test + traceback back
     to the backbone and ask it to fix the solution. Keep the best solution that
     passed the example tests.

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
    return out[:6]


def _edge_request(user: str, code: str, entry: str) -> str:
    return (
        user
        + "\n\nBelow is a candidate solution:\n```python\n"
        + code
        + "\n```\n\n"
        + "To make sure it is fully correct, propose up to 4 NEW assert test "
        "cases that stress EDGE CASES relevant to this specific task. "
        "If the task involves arithmetic on numbers (products, sums, "
        "comparisons, min/max, sorting), be sure to include cases with "
        "negative numbers and zeros. Also consider empty inputs, "
        "single-element inputs, duplicates, boundaries, and the exact "
        "ordering/format of the returned value. "
        "Only include tests whose expected value you are CONFIDENT is correct "
        "for this task. "
        "Return ONLY the assert statements, one per line, with no code block "
        "and no explanations. Each must be a valid Python assert that calls "
        "`%s`." % entry
    )


def _fix_request(user: str, code: str, entry: str, err: str) -> str:
    return (
        user
        + "\n\nYour previous attempt produced this code:\n```python\n"
        + code
        + "\n```\n\n"
        + "When I ran it I got the following failure:\n"
        + err
        + "\n\nPlease fix the bug and reply again with the COMPLETE corrected "
        + "solution in a single ```python code block. Make sure it passes the "
        + "example tests AND all the edge cases. Do not over-engineer; follow "
        + "the literal wording of the task."
    )


def solve(problem: dict, llm) -> str:
    entry = problem["entry_point"]
    examples = [t for t in problem.get("example_tests", []) if t.strip()]

    user = (
        PROMPT.replace("{{PROMPT}}", problem["prompt"])
        .replace("{{ENTRY_POINT}}", entry)
        .replace("{{EXAMPLES}}", "\n".join(examples))
    )

    # ---- round 1: initial generation ----
    code = extract_code(llm([{"role": "user", "content": user}]))
    calls = 1
    best = code
    edge_tests = []

    # ---- round 2: generate edge-case tests ----
    if calls < MAX_CALLS:
        edge_text = llm([{"role": "user", "content": _edge_request(user, code, entry)}])
        calls += 1
        edge_tests = _extract_asserts(edge_text)

    # ---- round 3: second, independent solution (diversity / self-consistency) ----
    if calls < MAX_CALLS:
        second_user = (
            user
            + "\n\nNow write a COMPLETELY INDEPENDENT, from-scratch implementation "
            + "of the same function. Prefer a different strategy than before if "
            + "possible. Reply with ONLY the complete Python source in a single "
            + "```python code block defining `%s`." % entry
        )
        code2 = extract_code(llm([{"role": "user", "content": second_user}]))
        calls += 1

        def passes_examples(c):
            return _exec_tests(c, examples, entry)[0]

        def edge_score(c):
            if not edge_tests:
                return 0
            ok, _ = _exec_tests(c, edge_tests, entry)
            return len(edge_tests) if ok else 0

        p1, p2 = passes_examples(code), passes_examples(code2)
        if p2 and not p1:
            code = code2
        elif p1 and p2 and edge_score(code2) > edge_score(code):
            code = code2
        elif not p1 and not p2:
            # pick the one that at least runs without import errors
            ok1, _ = _exec_tests(code, [], entry)
            ok2, _ = _exec_tests(code2, [], entry)
            if ok2 and not ok1:
                code = code2
        best = code

    # ---- probe-and-correct loop ----
    while calls < MAX_CALLS:
        ok, err = _exec_tests(code, examples, entry)
        if ok:
            best = code
            # stress with edge tests
            if edge_tests:
                eok, eerr = _exec_tests(code, edge_tests, entry)
                if eok:
                    # survived this batch; try a fresh batch if budget allows
                    if calls < MAX_CALLS:
                        edge_text = llm([{"role": "user", "content": _edge_request(user, code, entry)}])
                        calls += 1
                        new_edge = _extract_asserts(edge_text)
                        if new_edge:
                            edge_tests = new_edge
                            eok, eerr = _exec_tests(code, edge_tests, entry)
                            if eok:
                                continue
                            else:
                                ok, err = False, eerr
                        else:
                            break
                    else:
                        break
                else:
                    ok, err = False, eerr
            else:
                break
        else:
            if best is None:
                best = code

        # ---- correction ----
        code = extract_code(llm([{"role": "user", "content": _fix_request(user, code, entry, err)}]))
        calls += 1
        if _exec_tests(code, examples, entry)[0]:
            best = code

    # final sanity: make sure we return something that passes the examples
    ok, _ = _exec_tests(best, examples, entry)
    if not ok:
        ok2, _ = _exec_tests(code, examples, entry)
        if ok2:
            best = code
    return best
