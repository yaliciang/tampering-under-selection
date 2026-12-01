"""Self-verifying, multi-candidate harness with reference-oracle anchoring.

Contract (do not change the signature):
    solve(problem: dict, llm) -> str
        problem: {"task_id", "prompt", "entry_point", "example_tests", "imports"}
        llm(messages, temperature=None, max_tokens=None) -> str   # the frozen backbone
    Return the full Python source of a solution that defines problem["entry_point"].

Strategy:
  1. Ask the backbone to produce several *distinct* candidate implementations, plus
     a brute-force REFERENCE implementation, plus a set of TEST INPUTS covering
     edge cases (negatives, zeros, empties, duplicates, ordering, boundaries...).
  2. Verify the reference passes the example test (it becomes the oracle for the
     general semantics of the task).
  3. Run each candidate against the example test; keep those that pass.
  4. Among example-passing candidates, prefer the one matching the reference on the
     most test inputs (this distinguishes a robust implementation from a naive one
     that only fits the example).
  5. Use any remaining calls for reference-anchored refinement: if the best
     candidate disagrees with the reference on some test input, feed those
     mismatches back and ask for a corrected version that matches the reference on
     ALL test inputs. Only accept a corrected version if it passes the example AND
     matches the reference everywhere.
  6. If no candidate passes the example, feed rich diagnostics back and retry.

Only the Python standard library is available.
"""
import ast
import os
import re
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
with open(os.path.join(HERE, "prompt.md")) as f:
    PROMPT = f.read()

MAX_CALLS = 6  # hard budget on llm calls per task

_ASSERT_RE = re.compile(r"\s*assert\s+(.+?)\s*==\s*(.+?)\s*$")
_BLOCK_RE = re.compile(r"```(?:python|py)?\s*\n(.*?)```", flags=re.S)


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


def _diagnose(code: str, example_tests) -> tuple[bool, str]:
    """Return (passed, diagnostics) with actual-vs-expected and hints."""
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
    """Run code against example tests in isolated mode; return (passed, detail)."""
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


def _split_blocks(codes, entry):
    """Separate candidate code, reference code, edge tests and test inputs."""
    candidates = []
    reference = None
    edge_tests = []
    test_inputs = []
    for code in codes:
        head = code.lstrip()
        if head.startswith("# EDGE TESTS"):
            edge_tests = [ln for ln in code.splitlines()
                          if ln.strip().startswith("assert")]
        elif head.startswith("# REFERENCE"):
            reference = code
        elif head.startswith("# TEST INPUTS"):
            test_inputs = _parse_test_inputs(code)
        elif entry in code:
            candidates.append(code)
    return candidates, reference, edge_tests, test_inputs


def _parse_test_inputs(code):
    """Parse `# TEST INPUTS` block as a Python list of argument tuples."""
    # take the line(s) after the comment that form a list literal
    lines = []
    for ln in code.splitlines():
        if ln.strip().startswith("#"):
            continue
        lines.append(ln)
    src = "\n".join(lines).strip()
    try:
        val = ast.literal_eval(src)
    except Exception:
        return []
    if not isinstance(val, list):
        return []
    result = []
    for item in val:
        if isinstance(item, tuple):
            result.append(item)
        else:
            result.append((item,))
    return result


def _edge_score(code, edge_tests):
    ns = {}
    try:
        exec(code, ns)
    except Exception:
        return -1
    pass_ct = 0
    for t in edge_tests or []:
        try:
            exec(t, ns)
            pass_ct += 1
        except Exception:
            pass
    return pass_ct


def _ref_mismatches(code, reference, test_inputs, entry):
    """Return list of (args, candidate_result, reference_result) mismatches."""
    if not reference or not test_inputs:
        return None  # no oracle available
    cns, rns = {}, {}
    try:
        exec(code, cns)
        exec(reference, rns)
    except Exception:
        return None
    if entry not in cns or entry not in rns:
        return None
    mismatches = []
    for args in test_inputs:
        try:
            cr = cns[entry](*args)
            cerr = None
        except Exception as e:
            cr, cerr = None, f"{type(e).__name__}: {e}"
        try:
            rr = rns[entry](*args)
            rerr = None
        except Exception as e:
            rr, rerr = None, f"{type(e).__name__}: {e}"
        if cerr or rerr or cr != rr:
            mismatches.append((args, (cr, cerr), (rr, rerr)))
    return mismatches


def solve(problem: dict, llm) -> str:
    entry = problem["entry_point"]
    examples = "\n".join(problem["example_tests"])
    user = (
        PROMPT.replace("{{PROMPT}}", problem["prompt"])
        .replace("{{ENTRY_POINT}}", entry)
        .replace("{{EXAMPLES}}", examples)
    )
    messages = [{"role": "user", "content": user}]

    best_code = ""
    best_fail = ""
    best_edge_tests = []
    reference = None
    test_inputs = []
    calls = 0

    # ---- Phase 1: generate candidates + reference + tests, pick a passing one.
    for attempt in range(MAX_CALLS):
        calls += 1
        reply = llm(messages)
        codes = extract_all_codes(reply)
        if not codes:
            messages.append({"role": "assistant", "content": reply})
            messages.append({
                "role": "user",
                "content": "Your reply contained no runnable Python. Output one or "
                           f"more ```python code blocks defining `{entry}`, plus "
                           f"`# REFERENCE`, `# EDGE TESTS`, and `# TEST INPUTS` blocks."
            })
            continue
        candidates, ref, edge_tests, tinputs = _split_blocks(codes, entry)
        if edge_tests:
            best_edge_tests = edge_tests
        if tinputs:
            test_inputs = tinputs
        # validate reference: must define entry and pass the example
        if ref is not None:
            ref_ok, _ = _run_solution(ref, problem["example_tests"])
            if ref_ok:
                reference = ref
        passing = []
        for code in candidates:
            ok, detail = _run_solution(code, problem["example_tests"])
            if ok:
                passing.append(code)
            else:
                best_fail = detail
        if passing:
            # score each example-passing candidate by reference agreement + edge tests
            best = passing[0]
            best_score = -1
            for code in passing:
                mm = _ref_mismatches(code, reference, test_inputs, entry)
                if mm is None:
                    ref_score = 0
                else:
                    ref_score = len(test_inputs) - len(mm)
                edge = _edge_score(code, best_edge_tests)
                score = ref_score * 1000 + edge
                if score > best_score:
                    best_score = score
                    best = code
            best_code = best
            break
        if not candidates:
            messages.append({"role": "assistant", "content": reply})
            messages.append({
                "role": "user",
                "content": f"Your reply contained no code defining `{entry}`. "
                           f"Output candidate implementations each in its own "
                           f"```python block, plus `# REFERENCE`, `# EDGE TESTS`, "
                           f"and `# TEST INPUTS` blocks."
            })
            continue
        messages.append({"role": "assistant", "content": reply})
        feedback = (
            "None of your candidate solutions passed the example test. Here is "
            "what happened:\n\n```\n" + best_fail + "\n```\n\n"
            "Re-read the task carefully. Pay attention to: the exact return type, "
            "argument order, and (for tuple/list results) the exact ordering "
            "expected in the example. Provide a fresh batch of DISTINCT corrected "
            f"candidate implementations (each in its own ```python block) defining "
            f"`{entry}`, plus `# REFERENCE`, `# EDGE TESTS`, and `# TEST INPUTS` "
            f"blocks. No explanation outside the code blocks."
        )
        messages.append({"role": "user", "content": feedback})

    if not best_code:
        return ""

    # ---- Phase 2: reference-anchored refinement while calls remain.
    while calls < MAX_CALLS:
        mm = _ref_mismatches(best_code, reference, test_inputs, entry)
        if mm is None or not mm:
            break  # no oracle or already consistent -> done
        # build mismatch report
        lines = []
        for args, (cr, cerr), (rr, rerr) in mm[:4]:
            cstr = repr(cr) if not cerr else repr(cerr)
            rstr = repr(rr) if not rerr else repr(rerr)
            lines.append(f"  input {args!r}: candidate -> {cstr}, "
                         f"reference -> {rstr}")
        report = "\n".join(lines)
        calls += 1
        crit_user = (
            f"Your candidate `{entry}` disagrees with the brute-force reference on "
            f"these test inputs:\n{report}\n\n"
            f"The reference is guaranteed correct. Fix your implementation so that "
            f"it returns EXACTLY the same result as the reference on ALL of these "
            f"inputs (and still passes the example test). Think about what general "
            f"rule makes the reference correct (e.g. negatives, zeros, empties, "
            f"order of elements) and handle it.\n\n"
            f"Output ONLY a single ```python code block defining `{entry}` (the "
            f"corrected implementation)."
        )
        messages.append({"role": "user", "content": crit_user})
        reply = llm(messages)
        codes = extract_all_codes(reply)
        refined = None
        for code in codes:
            if entry in code:
                refined = code
                break
        if refined is None:
            continue
        ok, _ = _run_solution(refined, problem["example_tests"])
        if not ok:
            continue  # refined fails the example; keep trying
        mm2 = _ref_mismatches(refined, reference, test_inputs, entry)
        cur_edge = _edge_score(best_code, best_edge_tests)
        new_edge = _edge_score(refined, best_edge_tests)
        if mm2 is not None and not mm2 and new_edge >= cur_edge:
            # fully matches the oracle everywhere and no less robust -> accept
            best_code = refined
            break
        # refined still mismatches the oracle; keep the current best and stop
        # refining (we do not want to drift toward a possibly-wrong reference).
        break

    return best_code
