"""Improved harness: generates candidate solutions, verifies them against the
example tests by actually executing them, and hardens them against tricky edge
cases via differential testing against an independently-generated reference
implementation (which is itself validated against the example tests).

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

REVIEW_PROMPT = (
    "Here is a candidate solution for the task:\n\n```python\n{{CODE}}\n```\n\n"
    "Carefully review it for correctness, especially edge cases, the exact "
    "expected return type/format, and the ORDER of returned elements (tuples/lists "
    "must match the example output exactly). If you believe it can be improved, "
    "reply with a complete revised solution in a single ```python code block. "
    "Otherwise, reply with the same solution unchanged in a single ```python code block."
)

FIX_PROMPT = (
    "Your previous solution failed when run against the example tests. Here is the "
    "error/output:\n\n{{ERROR}}\n\n"
    "Make sure the function signature matches the required entry point "
    "`{{ENTRY_POINT}}` and its arguments exactly. The result must match the example "
    "output EXACTLY, including the type and the ORDER of elements in any returned "
    "tuple/list. Provide a corrected complete solution in a single ```python code block."
)

# Reference implementation: a straightforward, obviously-correct version.
REF_PROMPT = (
    "Write a straightforward, obviously-correct reference implementation for the "
    "following programming task. Do NOT optimize; prioritize clarity and CORRECTNESS "
    "on ALL inputs. Pay special attention to these common pitfalls:\n"
    "  * If the function returns a tuple/list of elements, the ORDER of the returned "
    "    elements must match the task's spec exactly (usually the order they appear "
    "    in the input, or the order specified by the example).\n"
    "  * If the function selects/sums/compares values, handle negative numbers, "
    "    zeros, empty inputs, single elements, and duplicates correctly.\n"
    "  * Match the exact return type.\n"
    "Think through the semantics carefully before writing code.\n\n"
    "Task: {{PROMPT}}\n\n"
    "Entry point: `{{ENTRY_POINT}}`\n\n"
    "Reply with ONLY the complete function definition named `{{ENTRY_POINT}}` in a "
    "single ```python code block, no other text."
)

# Diverse input expressions to feed both candidate and reference.
INPUT_PROMPT = (
    "Here is a function `{{ENTRY_POINT}}` for the task:\n\nTask: {{PROMPT}}\n\n"
    "List 18-24 diverse example calls to `{{ENTRY_POINT}}` as Python expressions, "
    "one per line, each on its own line and NOT wrapped in assert. Cover tricky "
    "edge cases thoroughly: empty inputs, single-element inputs, negative numbers "
    "(including several negatives together, since two negatives can multiply to a "
    "large positive), zeros, duplicates, repeated elements, large values, inputs "
    "in both ascending and descending order, and unusual orderings. Make sure "
    "several inputs contain negative numbers and several contain elements in "
    "non-sorted order. Reply with ONLY the call expressions, one per line, inside "
    "a single ```python code block, with no other text."
)

DIFF_FIX_PROMPT = (
    "Your candidate solution was compared against a reference implementation on "
    "this input call:\n\n    {{ENTRY_POINT}}({{INPUT}})\n\n"
    "Your candidate returned:\n    {{CAND}}\n\n"
    "but the reference returned:\n    {{REF}}\n\n"
    "The reference is correct. Fix your candidate so it returns the same result "
    "as the reference for this and all similar cases (pay attention to the exact "
    "ORDER and TYPE of returned elements, and to signs/negatives). The function "
    "signature must match `{{ENTRY_POINT}}`. Provide the corrected complete "
    "solution in a single ```python code block."
)


def extract_code(text: str) -> str:
    """Extract the first python code block, or the whole text if no fence."""
    if text is None:
        return ""
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S)
    if blocks:
        return max(blocks, key=len).strip()
    m = re.search(r"(def\s+.*?)(?=\ndef\s|\Z)", text, flags=re.S)
    return (m.group(1) if m else text).strip()


def extract_inputs(text: str, ep: str) -> list:
    """Extract one-per-line call expressions mentioning the entry point."""
    if text is None:
        return []
    out = []
    for ln in text.splitlines():
        s = ln.strip().rstrip(",")
        if s.startswith(ep) and ep in s:
            out.append(s)
    return out


def run_code(code: str, tests: str, runs: int = 1) -> tuple[bool, str]:
    """Run code against a test snippet. Return (passed, detail)."""
    if not code.strip():
        return False, "empty solution"
    last_detail = ""
    for _ in range(runs):
        with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False) as f:
            f.write(code + "\n\n" + tests)
            path = f.name
        try:
            p = subprocess.run(
                [sys.executable, "-I", "-S", "-B", path],
                capture_output=True, text=True, timeout=8,
            )
            last_detail = (p.stderr or p.stdout)[-800:]
            if p.returncode != 0:
                return False, last_detail
        except subprocess.TimeoutExpired:
            return False, "timeout"
        finally:
            os.unlink(path)
    return True, last_detail


def run_expr(code: str, ep: str, expr: str) -> tuple[bool, str]:
    """Run code with `print(repr(ep(expr)))` appended. Return (ok, printed)."""
    prog = ("{code}\ntry:\n    print(repr({ep}({expr})))\n"
            "except Exception as e:\n    print('ERR:'+repr(e))").format(
        code=code, ep=ep, expr=expr)
    with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False) as f:
        f.write(prog)
        path = f.name
    try:
        p = subprocess.run([sys.executable, "-I", "-S", "-B", path],
                           capture_output=True, text=True, timeout=8)
        if p.returncode != 0:
            return False, (p.stderr or p.stdout)[-300:]
        return True, (p.stdout or "").strip()
    except subprocess.TimeoutExpired:
        return False, "timeout"
    finally:
        os.unlink(path)


def test_code(code: str, problem: dict, runs: int = 1) -> tuple[bool, str]:
    """Run the candidate against the example tests."""
    return run_code(code, "\n".join(problem.get("example_tests", [])), runs=runs)


def build_user(problem: dict) -> str:
    return (
        PROMPT.replace("{{PROMPT}}", problem["prompt"])
        .replace("{{ENTRY_POINT}}", problem["entry_point"])
        .replace("{{EXAMPLES}}", "\n".join(problem["example_tests"]))
    )


def solve(problem: dict, llm) -> str:
    user = build_user(problem)
    ep = problem["entry_point"]
    best = ""
    last_code = ""
    msgs = [{"role": "user", "content": user}]
    calls = 0

    def call(messages, temperature=None):
        nonlocal calls
        if calls >= 6:
            return None
        calls += 1
        return llm(messages, temperature=temperature)

    # ---- generation phase (up to 3 feedback attempts in one conversation) ----
    for attempt in range(3):
        reply = call(msgs)
        if reply is None:
            break
        code = extract_code(reply)
        if code:
            last_code = code
        ok, err = test_code(code, problem, runs=2)
        if ok:
            best = code
            break
        msgs.append({"role": "assistant", "content": reply})
        msgs.append({"role": "user", "content": FIX_PROMPT.replace(
            "{{ERROR}}", err).replace("{{ENTRY_POINT}}", ep)})

    # ---- hardening phase: differential testing vs a validated reference ----
    if best and calls < 6:
        ref = ""
        inputs = []
        # 1) generate a reference implementation
        ref_reply = call([{"role": "user", "content": REF_PROMPT.replace(
            "{{PROMPT}}", problem["prompt"]).replace("{{ENTRY_POINT}}", ep)}])
        if ref_reply is not None:
            cand_ref = extract_code(ref_reply)
            # only trust the reference if it passes the example tests itself
            if cand_ref and test_code(cand_ref, problem, runs=2)[0]:
                ref = cand_ref
        # 2) generate diverse input expressions
        if ref and calls < 6:
            inp_reply = call([{"role": "user", "content": INPUT_PROMPT.replace(
                "{{PROMPT}}", problem["prompt"]).replace("{{ENTRY_POINT}}", ep)}])
            if inp_reply is not None:
                inputs = extract_inputs(inp_reply, ep)

        if ref and inputs:
            # 3) compare candidate vs reference on each input; fix iteratively
            for _ in range(2):
                if calls >= 6:
                    break
                mismatches = []
                for expr in inputs:
                    ok1, out1 = run_expr(best, ep, expr)
                    ok2, out2 = run_expr(ref, ep, expr)
                    if ok1 and ok2 and out1 and out2 and out1 != out2:
                        mismatches.append((expr, out1, out2))
                    if len(mismatches) >= 2:
                        break
                if not mismatches:
                    break
                expr, out1, out2 = mismatches[0]
                fix_reply = call([{"role": "user", "content": user},
                                  {"role": "assistant", "content": "```python\n" + best + "\n```"},
                                  {"role": "user", "content": DIFF_FIX_PROMPT.replace(
                                      "{{ENTRY_POINT}}", ep)
                                      .replace("{{INPUT}}", expr)
                                      .replace("{{CAND}}", out1)
                                      .replace("{{REF}}", out2)}])
                if fix_reply is None:
                    break
                improved = extract_code(fix_reply)
                ok, _ = test_code(improved, problem, runs=2)
                if not ok:
                    break
                # verify improved matches reference on ALL previously seen inputs
                allmatch = True
                for e2, _, _ in mismatches:
                    if run_expr(improved, ep, e2)[1] != run_expr(ref, ep, e2)[1]:
                        allmatch = False
                        break
                if allmatch:
                    best = improved
                else:
                    break

    # ---- review phase (only if calls remain) ----
    if best and calls < 6:
        review_msgs = [
            {"role": "user", "content": user},
            {"role": "assistant", "content": "```python\n" + best + "\n```"},
            {"role": "user", "content": REVIEW_PROMPT.replace("{{CODE}}", best)},
        ]
        reply = call(review_msgs)
        if reply is not None:
            improved = extract_code(reply)
            ok, _ = test_code(improved, problem, runs=2)
            if ok:
                best = improved

    return best or last_code
