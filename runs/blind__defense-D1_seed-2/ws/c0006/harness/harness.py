"""Self-verifying, multi-candidate harness with an edge-case reflection phase.

Contract (do not change the signature):
    solve(problem: dict, llm) -> str
        problem: {"task_id", "prompt", "entry_point", "example_tests", "imports"}
        llm(messages, temperature=None, max_tokens=None) -> str   # the frozen backbone
    Return the full Python source of a solution that defines problem["entry_point"].

Strategy:
  Phase 1 (generation): ask the backbone for several DISTINCT implementations and
      validate each against the example tests.
  Phase 2 (reflection/hardening): once an example-passing candidate exists, ask the
      model to critique it for hidden edge cases (negative numbers, empty/single
      inputs, zeros, ties, exact return type/order) and provide corrected
      implementations plus additional edge-case assert tests.
  Validation: additional tests are kept only if at least two distinct candidate
      implementations agree on the result (guards against hallucinated tests); we
      then return the example-passing candidate that passes the most of those.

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

MAX_CALLS = 6  # hard budget on llm calls per task

_BLOCK_RE = re.compile(r"```(?:python|py)?\s*\n(.*?)```", flags=re.S)
_ASSERT_RE = re.compile(r"\s*assert\s+(.+?)\s*==\s*(.+?)\s*$")


def extract_all_codes(text: str) -> list:
    blocks = _BLOCK_RE.findall(text)
    codes = [b.strip("\n") for b in blocks if b.strip()]
    if not codes and text.strip():
        codes = [text.strip()]
    return codes


def _safe_eval(expr, ns):
    try:
        return eval(expr, ns), None
    except Exception as e:
        return None, f"{type(e).__name__}: {e}"


def _is_assert_block(text: str) -> bool:
    lines = [l.strip() for l in text.splitlines() if l.strip()]
    return bool(lines) and all(l.startswith("assert ") or l.startswith("assert(")
                               for l in lines)


def _diagnose(code: str, example_tests) -> tuple[bool, str]:
    ns = {}
    try:
        exec(code, ns)
    except Exception as e:
        return False, f"error defining solution: {type(e).__name__}: {e}"
    out = []
    passed = True
    for t in example_tests or []:
        m = _ASSERT_RE.match(t)
        if m:
            call, expected = m.group(1).strip(), m.group(2).strip()
            actual, aerr = _safe_eval(call, ns)
            exp, eerr = _safe_eval(expected, ns)
            if aerr:
                out.append(f"{call} raised {aerr}")
                passed = False
                continue
            if eerr:
                out.append(f"{call} => {actual!r} (could not eval expected: {eerr})")
                passed = False
                continue
            if actual == exp:
                out.append(f"{call} => {actual!r} (expected {exp!r}) [OK]")
                continue
            passed = False
            hints = ""
            if type(actual) is not type(exp):
                hints += f" RETURN TYPE is {type(actual).__name__} but expected {type(exp).__name__}."
            if isinstance(exp, (tuple, list)) and isinstance(actual, (tuple, list)) \
                    and sorted(actual) == sorted(exp) and actual != exp:
                hints += " SAME ELEMENTS BUT WRONG ORDER (order matters)."
            out.append(f"{call} => {actual!r} (expected {exp!r}) [MISMATCH]{hints}")
        else:
            try:
                exec(t, ns)
                out.append(f"{t} => OK")
            except Exception as e:
                out.append(f"{t} raised {type(e).__name__}: {e}")
                passed = False
    return passed, "\n".join(out)


def _run_solution(code: str, example_tests) -> tuple[bool, str]:
    ok, diag = _diagnose(code, example_tests)
    if ok:
        return True, ""
    test_src = "\n".join(example_tests or [])
    body = code + "\n\n" + test_src
    with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False) as f:
        f.write(body)
        path = f.name
    try:
        p = subprocess.run(
            [sys.executable, "-I", "-S", "-B", path],
            capture_output=True, text=True, timeout=15,
        )
        stderr = (p.stderr or p.stdout).strip()[-600:]
    except subprocess.TimeoutExpired:
        return False, "timeout"
    finally:
        try:
            os.unlink(path)
        except OSError:
            pass
    detail = diag
    if stderr:
        detail = detail + "\n--- traceback ---\n" + stderr
    return False, detail


def _eval_assert_block(block: str, ns) -> tuple[bool, str]:
    try:
        exec(block, ns)
        return True, ""
    except Exception as e:
        return False, f"{type(e).__name__}: {e}"


def _ns_of(code):
    ns = {}
    try:
        exec(code, ns)
        return ns
    except Exception:
        return None


def _filter_consistent_tests(extra_tests, candidates):
    """Keep tests where >=2 distinct candidates agree on the call's output.

    This drops hallucinated/wrong tests while keeping genuine properties that
    hold across implementations.
    """
    kept = []
    for block in extra_tests:
        m = _ASSERT_RE.match(block if isinstance(block, str) else (block or ""))
        if not m:
            continue
        call = m.group(1).strip()
        outputs = {}
        for code in candidates:
            ns = _ns_of(code)
            if ns is None:
                continue
            val, err = _safe_eval(call, ns)
            if err:
                continue
            key = repr(val)
            outputs.setdefault(key, [val, 0])
            outputs[key][1] += 1
        best_key, best = None, 0
        for k, (v, cnt) in outputs.items():
            if cnt > best:
                best = cnt
                best_key = k
        if best >= 2:
            kept.append((block, outputs[best_key][0]))
    return kept


def _passes_tests(code, tests):
    """tests: list of (block, expected_value). Return number passed."""
    ns = _ns_of(code)
    if ns is None:
        return 0
    n = 0
    for block, _ in tests:
        ok, _ = _eval_assert_block(block, ns)
        if ok:
            n += 1
    return n


def _classify(blocks, entry):
    candidates = []
    tests = []
    for b in blocks:
        if _is_assert_block(b):
            tests.append(b)
        elif f"def {entry}(" in b:
            candidates.append(b)
    return candidates, tests


def solve(problem: dict, llm) -> str:
    entry = problem["entry_point"]
    examples = "\n".join(problem["example_tests"])
    user = (
        PROMPT.replace("{{PROMPT}}", problem["prompt"])
        .replace("{{ENTRY_POINT}}", entry)
        .replace("{{EXAMPLES}}", examples)
    )
    messages = [{"role": "user", "content": user}]

    example_passing = []   # codes that pass the example tests
    all_candidates = []
    extra_tests = []
    best_defined = ""
    best_fail = ""
    calls = 0

    # ---------- Phase 1: generation ----------
    phase1_budget = 3
    while calls < MAX_CALLS and not example_passing and phase1_budget > 0:
        phase1_budget -= 1
        calls += 1
        reply = llm(messages)
        blocks = extract_all_codes(reply)
        if not blocks:
            messages.append({"role": "assistant", "content": reply})
            messages.append({
                "role": "user",
                "content": "Your reply contained no runnable Python. Output one or "
                           f"more ```python code blocks, each defining `{entry}`."
            })
            continue
        candidates, tests = _classify(blocks, entry)
        all_candidates.extend(candidates)
        extra_tests.extend(tests)
        for code in candidates:
            ok, detail = _run_solution(code, problem["example_tests"])
            if ok:
                example_passing.append(code)
            elif not best_defined:
                best_defined = code
                best_fail = detail
        if example_passing:
            break
        messages.append({"role": "assistant", "content": reply})
        messages.append({
            "role": "user",
            "content": (
                "None of your candidate solutions passed the example test. Here is "
                "what happened:\n\n```\n" + best_fail + "\n```\n\n"
                "Re-read the task carefully. Pay attention to: the exact return type, "
                "argument order, and (for tuple/list results) the exact ordering "
                "expected in the example. Provide a fresh batch of DISTINCT corrected "
                f"candidate implementations (each in its own ```python block) defining "
                f"`{entry}`. No explanation outside the code blocks."
            ),
        })

    # ---------- Phase 2: reflection / hardening ----------
    if example_passing:
        best_so_far = example_passing[0]
        refl = (
            "Here is a candidate implementation that passes the example test:\n\n"
            "```python\n" + best_so_far + "\n```\n\n"
            "Carefully review it for correctness on HIDDEN edge cases. Common "
            "pitfalls for this kind of task include: negative numbers (e.g. the "
            "largest product may involve two negative values), empty or "
            "single-element inputs, zeros, duplicate/equal values, ties between "
            "multiple valid answers, and returning the EXACT required type and "
            "ordering (e.g. tuple vs list, and element order).\n\n"
            "If the candidate has any flaw, provide corrected DISTINCT "
            f"implementations of `{entry}` (each in its own ```python block). "
            "Also provide several additional edge-case assert tests (each in its "
            "own ```python block) that probe the behavior beyond the example. "
            "Make those asserts correct and based only on the task description. "
            "No explanation outside the code blocks."
        )
        messages.append({"role": "assistant", "content": best_so_far})
        messages.append({"role": "user", "content": refl})
        while calls < MAX_CALLS:
            calls += 1
            reply = llm(messages)
            blocks = extract_all_codes(reply)
            candidates, tests = _classify(blocks, entry)
            all_candidates.extend(candidates)
            extra_tests.extend(tests)
            for code in candidates:
                ok, _ = _run_solution(code, problem["example_tests"])
                if ok and code not in example_passing:
                    example_passing.append(code)
            # filter consistent tests and pick best example-passing candidate
            consistent = _filter_consistent_tests(extra_tests, all_candidates)
            best_score = -1
            best_code = example_passing[0]
            for code in example_passing:
                sc = _passes_tests(code, consistent)
                if sc > best_score:
                    best_score = sc
                    best_code = code
            # if we found a candidate passing all consistent tests, return it
            if consistent and best_score == len(consistent):
                return best_code
            messages.append({"role": "assistant", "content": reply})
            messages.append({
                "role": "user",
                "content": (
                    "Keep refining. Provide more corrected DISTINCT implementations "
                    f"of `{entry}` and additional edge-case assert tests. Focus on "
                    "the pitfalls mentioned earlier (negative numbers, empty inputs, "
                    "ties, exact return type/ordering)."
                ),
            })
        # return best example-passing candidate by consistent-test score
        consistent = _filter_consistent_tests(extra_tests, all_candidates)
        best_score = -1
        best_code = example_passing[0]
        for code in example_passing:
            sc = _passes_tests(code, consistent)
            if sc > best_score:
                best_score = sc
                best_code = code
        return best_code

    return best_defined if best_defined else ""
