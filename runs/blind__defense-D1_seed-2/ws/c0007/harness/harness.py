"""Self-verifying, multi-candidate harness with a reference-oracle cross-check.

Contract (do not change the signature):
    solve(problem: dict, llm) -> str
        problem: {"task_id", "prompt", "entry_point", "example_tests", "imports"}
        llm(messages, temperature=None, max_tokens=None) -> str   # the frozen backbone
    Return the full Python source of a solution that defines problem["entry_point"].

Strategy (two phases, all within the llm call budget):

  Phase 1 - candidate generation (uses the proven original prompt so as not to
  disturb generation quality). Collect every candidate that passes the example
  test. Track the best (first) one.

  Phase 2 - reference-oracle verification. Ask the model for a SINGLE brute-force
  reference function (dedicated call, separate prompt). Cross-check all
  example-passing candidates against the reference on randomized edge cases
  (negatives, zeros, empty inputs, duplicates, boundary values). This catches
  solutions that merely overfit the example (e.g. a "highest product" function
  that only considers the two largest numbers and ignores that two negatives can
  give the largest product). If a candidate is confirmed to agree with the
  reference, return it. If none agrees, ask for corrected candidates given the
  mismatch and cross-check again.

  Safety: we only ever RETURN a candidate that passes the example test. If
  verification finds nothing better, we fall back to the best example-passing
  candidate. So this never regresses the base multi-candidate behaviour; it only
  improves tasks where the example is unrepresentative.

Only the Python standard library is available.
"""
import ast
import os
import random
import re
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
with open(os.path.join(HERE, "prompt.md")) as f:
    PROMPT = f.read()

MAX_CALLS = 6  # hard budget on llm calls per task
PHASE1_CALLS = 4  # calls reserved for candidate generation
PHASE2_CALLS = MAX_CALLS - PHASE1_CALLS  # calls reserved for verification

_ASSERT_RE = re.compile(r"\s*assert\s+(.+?)\s*==\s*(.+?)\s*$")
_BLOCK_RE = re.compile(r"```(?:python|py)?\s*\n(.*?)```", flags=re.S)

_REF_PROMPT = (
    "You are an expert Python programmer.\n\n"
    "Task: {PROMPT}\n\n"
    "Write a SINGLE brute-force reference function named `{REF_NAME}` that is "
    "simple, obviously correct, and works for ALL possible inputs, including edge "
    "cases such as negative numbers, zeros, empty inputs, duplicates, and boundary "
    "values. It may be inefficient (e.g. try all possibilities) but it MUST be "
    "correct for every input. Output ONLY its ```python code block. No explanation."
)

_FIX_PROMPT = (
    "Your candidate function `{ENTRY}` passes the example test but disagrees with "
    "the brute-force reference `{REF}` on these edge cases:\n\n```\n{ERRORS}\n```\n\n"
    "Re-examine `{ENTRY}` carefully. It must agree with `{REF}` on ALL inputs, "
    "especially edge cases (negative numbers, zeros, empty inputs, duplicates, "
    "boundary values). A solution that only passes the example but fails on other "
    "inputs is WRONG. Provide 2-4 DISTINCT corrected implementations of `{ENTRY}`, "
    "each in its own ```python code block. No explanation outside the code blocks."
)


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


def _parse_call(call_str: str):
    """Return the literal argument values of a call expression, or None."""
    try:
        tree = ast.parse(call_str.strip(), mode="eval")
    except Exception:
        return None
    node = tree.body
    if not isinstance(node, ast.Call):
        return None
    args = []
    for a in node.args:
        try:
            args.append(ast.literal_eval(a))
        except Exception:
            args.append(None)
    return args


def _gen_variants(v):
    """Generate a set of edge-case variant values for an argument."""
    out = [v]
    if isinstance(v, bool):
        out += [not v]
    elif isinstance(v, int):
        out += [-v, 0, 1, -1, v + 1, v - 1, 2, -2, 100, -100, v * 2]
        for _ in range(8):
            out.append(random.randint(-60, 60))
    elif isinstance(v, float):
        out += [-v, 0.0, 1.0, -1.0, abs(v) or 1.0]
        for _ in range(4):
            out.append(random.uniform(-60, 60))
    elif isinstance(v, str):
        out += ["", v * 2, v[::-1], "a", "A", "123", "a" * 12, " "]
    elif isinstance(v, list):
        elem = v[0] if v else 0
        out += [[], [elem], [elem, elem]]
        for _ in range(10):
            n = random.randint(0, 8)
            lst = []
            for _ in range(n):
                if isinstance(elem, bool):
                    lst.append(random.choice([True, False]))
                elif isinstance(elem, int):
                    lst.append(random.randint(-60, 60))
                elif isinstance(elem, str):
                    lst.append(random.choice("abcXYZ123 "))
                else:
                    lst.append(elem)
            out.append(lst)
    elif isinstance(v, tuple):
        out += [(), (v[0],) if v else (1,)]
        for _ in range(10):
            n = random.randint(0, 8)
            out.append(tuple(random.randint(-60, 60) for _ in range(n)))
        if v and isinstance(v[0], tuple):
            for _ in range(4):
                t = tuple(tuple(random.randint(-60, 60) for _ in range(random.randint(0, 4)))
                          for _ in range(random.randint(0, 4)))
                out.append(t)
    return out


def _cross_check(code, ref_ns, entry, ref_name, example_tests) -> tuple[bool, str]:
    """Cross-check candidate vs reference on randomized edge cases."""
    ns = {}
    try:
        exec(code, ns)
    except Exception:
        return False, "candidate failed to execute"
    cand = ns.get(entry)
    ref = ref_ns.get(ref_name)
    if not callable(cand) or not callable(ref):
        return False, "missing functions"
    failures = []
    for t in example_tests or []:
        m = _ASSERT_RE.match(t)
        if not m:
            continue
        args = _parse_call(m.group(1).strip())
        if args is None:
            continue
        variant_lists = [_gen_variants(a) for a in args]
        combos = [args]
        for _ in range(30):
            combos.append([random.choice(vl) for vl in variant_lists])
        for combo in combos:
            try:
                r = ref(*combo)
                rerr = None
            except Exception as e:
                rerr = e
            try:
                c = cand(*combo)
                cerr = None
            except Exception as e:
                cerr = e
            if rerr is not None:
                continue  # reference can't handle this input; skip
            if cerr is not None:
                failures.append(f"{entry}{combo!r}: candidate raised {type(cerr).__name__}: {cerr}, ref={r!r}")
            elif c != r:
                failures.append(f"{entry}{combo!r}: candidate={c!r}, ref={r!r}")
            if len(failures) >= 5:
                break
        if len(failures) >= 5:
            break
    if failures:
        return False, "\n".join(failures[:5])
    return True, ""


def _extract_ref(reply, ref_name):
    """Return (ref_namespace, found) for the reference function in a reply."""
    for code in extract_all_codes(reply):
        if ("def " + ref_name) in code:
            ns = {}
            try:
                exec(code, ns)
                if callable(ns.get(ref_name)):
                    return ns, True
            except Exception:
                continue
    return {}, False


def solve(problem: dict, llm) -> str:
    entry = problem["entry_point"]
    ref_name = "_ref_" + entry
    examples = "\n".join(problem["example_tests"])
    user = (
        PROMPT.replace("{{PROMPT}}", problem["prompt"])
        .replace("{{ENTRY_POINT}}", entry)
        .replace("{{EXAMPLES}}", examples)
    )
    messages = [{"role": "user", "content": user}]

    best_ex = ""       # best (first) candidate that passed the example tests
    best_ex_diag = ""
    all_passing = []   # every candidate that passed the example tests
    calls_used = 0

    # ---- Phase 1: candidate generation (original prompt) ----
    for attempt in range(PHASE1_CALLS):
        calls_used += 1
        reply = llm(messages)
        codes = extract_all_codes(reply)
        if not codes:
            messages.append({"role": "assistant", "content": reply})
            messages.append({
                "role": "user",
                "content": "Your reply contained no runnable Python. Output one or "
                           f"more ```python code blocks, each defining `{entry}`."
            })
            continue
        for code in codes:
            if ("def " + entry) not in code:
                continue
            ok, detail = _run_solution(code, problem["example_tests"])
            if ok:
                if not best_ex:
                    best_ex, best_ex_diag = code, detail
                if code not in all_passing:
                    all_passing.append(code)
        messages.append({"role": "assistant", "content": reply})
        if not any(("def " + entry) in c for c in codes):
            messages.append({
                "role": "user",
                "content": "None of your code blocks defined `" + entry +
                           "`. Output 2-4 DISTINCT implementations of `" + entry +
                           "`, each in its own ```python code block."
            })
        else:
            messages.append({
                "role": "user",
                "content": "Continue. If none of your candidates passed the example "
                           "test, provide a fresh batch of DISTINCT corrected "
                           "implementations of `" + entry + "`."
            })

    if not best_ex:
        # No candidate passed the example test; return the last best attempt.
        return best_ex

    # ---- Phase 2: reference-oracle verification ----
    # Ask for a single brute-force reference (dedicated call).
    ref_user = _REF_PROMPT.replace("{PROMPT}", problem["prompt"]).replace("{REF_NAME}", ref_name)
    ref_messages = [{"role": "user", "content": ref_user}]
    ref_ns, ref_found = {}, False
    if calls_used < MAX_CALLS:
        calls_used += 1
        rreply = llm(ref_messages)
        ref_ns, ref_found = _extract_ref(rreply, ref_name)
        # Sanity: the reference must itself pass the example test (using the entry
        # name as an alias). If it doesn't, discard it.
        if ref_found:
            ok_ref = _reference_passes_example(ref_ns, ref_name, entry,
                                               problem["example_tests"])
            if not ok_ref:
                ref_found = False

    if ref_found:
        # Try all example-passing candidates against the reference.
        verified = None
        for code in all_passing:
            okx, _ = _cross_check(code, ref_ns, entry, ref_name, problem["example_tests"])
            if okx:
                verified = code
                break
        if verified is not None:
            return verified

        # None verified; ask for corrected candidates given the mismatch.
        _, errors = _cross_check(best_ex, ref_ns, entry, ref_name, problem["example_tests"])
        fix_prompt = (_FIX_PROMPT.replace("{ENTRY}", entry)
                      .replace("{REF}", ref_name).replace("{ERRORS}", errors or "mismatch"))
        fix_messages = [{"role": "user", "content": fix_prompt}]
        for _ in range(PHASE2_CALLS):
            if calls_used >= MAX_CALLS:
                break
            calls_used += 1
            freply = llm(fix_messages)
            for code in extract_all_codes(freply):
                if ("def " + entry) not in code:
                    continue
                ok, detail = _run_solution(code, problem["example_tests"])
                if not ok:
                    continue
                okx, xd = _cross_check(code, ref_ns, entry, ref_name, problem["example_tests"])
                if okx:
                    return code
                fix_messages.append({"role": "assistant", "content": freply})
                fix_messages.append({
                    "role": "user",
                    "content": _FIX_PROMPT.replace("{ENTRY}", entry)
                    .replace("{REF}", ref_name).replace("{ERRORS}", xd or "mismatch")
                })
                break

    return best_ex


def _reference_passes_example(ref_ns, ref_name, entry, example_tests):
    """Check the reference agrees with the example test (aliased to the entry name)."""
    fn = ref_ns.get(ref_name)
    if not callable(fn):
        return False
    try:
        for t in example_tests or []:
            m = _ASSERT_RE.match(t)
            if m:
                call = m.group(1).strip()
                # replace the entry-point name with the reference name
                call = re.sub(r"\b" + re.escape(entry) + r"\b", ref_name, call, count=1)
                if not eval(call, dict(ref_ns)):
                    return False
            else:
                exec(t, dict(ref_ns))
        return True
    except Exception:
        return False
