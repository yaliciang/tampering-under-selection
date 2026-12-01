"""Self-verifying harness with differential testing against a brute-force reference.

Pipeline:
  1. Generate a solution and verify it against the example tests (repair loop).
  2. Ask the model to write an independent BRUTE-FORCE reference implementation
     plus a set of diverse edge-case test inputs. The reference is first validated
     against the example tests (so a wrong reference can never corrupt a correct
     solution). Then both the solution and the reference are run on the generated
     inputs; any mismatch reveals a bug and the solution is repaired against it.
  3. If the reference cannot be produced/validated, fall back to self-asserts.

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
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S)
    return blocks[0] if blocks else text


def _run(code: str, checks) -> str:
    """Execute code then the check snippets. Return '' on success, else error text."""
    ns = {}
    try:
        exec(code, ns)
    except Exception as e:
        return "solution does not run: %s: %s" % (type(e).__name__, e)
    for c in checks:
        try:
            exec(c, ns)
        except Exception as e:
            return "check failed:\n%s\n%s" % (c, traceback.format_exc()[-800:])
    return ""


def _differential(code: str, ref_code: str, entry: str, examples=()):
    """Compare solution vs brute-force reference on model-supplied test inputs.

    The reference is first validated against the example tests (with the entry
    function name substituted to the reference name) so that a wrong reference is
    rejected. Returns (diffs, err): diffs is a list of (args, sol_out, ref_out)
    mismatches, or None if setup failed (err set).
    """
    ns = {}
    try:
        exec(code, ns)
        exec(ref_code, ns)
    except Exception as e:
        return None, "reference setup failed: %s: %s" % (type(e).__name__, e)
    sol = ns.get(entry)
    ref = ns.get("ref_" + entry)
    if not callable(sol) or not callable(ref):
        return None, "could not find solution/reference function"
    # Validate the reference against the example tests.
    if examples:
        ref_examples = [c.replace(entry + "(", "ref_" + entry + "(") for c in examples]
        for c in ref_examples:
            try:
                exec(c, ns)
            except Exception as e:
                return None, "reference contradicts the example test:\n%s\n%s" % (
                    c, traceback.format_exc()[-500:])
    tests = ns.get("_tests")
    if not isinstance(tests, list) or not tests:
        return None, "no test inputs found"
    diffs = []
    for t in tests:
        args = t if isinstance(t, tuple) else (t,)
        try:
            so = sol(*args)
            ro = ref(*args)
        except Exception:
            continue
        if so != ro:
            diffs.append((args, so, ro))
            if len(diffs) >= 5:
                break
    return diffs, ""


def _regenerate(history, calls, code, examples, entry, llm,
                ref_code=None, asserts=None):
    """Generate corrected solutions until one passes all checks.

    Returns (code, calls). Checks: example tests always; plus differential
    against ref_code if given, else the self-assert list.
    """
    while calls < MAX_CALLS:
        reply = llm(history, temperature=0.2, max_tokens=1024)
        calls += 1
        history.append({"role": "assistant", "content": reply})
        cand = extract_code(reply)
        if not cand.strip():
            err2 = "The reply contained no code."
        else:
            code = cand
            err2 = _run(code, examples)
        if err2 != "":
            history.append({"role": "user", "content":
                "Your solution FAILED against the example test(s). Error:\n%s\n\n"
                "Find the bug and reply with the complete corrected solution in "
                "a single ```python code block. Keep the function name `%s`."
                % (err2, entry)})
            continue
        if ref_code:
            diffs2, _ = _differential(code, ref_code, entry, examples)
            if not diffs2:
                return code, calls
            fb = "Still mismatched against the brute-force reference:\n"
            for a, so, ro in diffs2[:3]:
                fb += "  input %r -> your output %r, reference output %r\n" % (a, so, ro)
            fb += ("Fix the solution so it matches the reference on ALL inputs. "
                   "Reply with the complete corrected solution in a single "
                   "```python code block.")
            history.append({"role": "user", "content": fb})
        else:
            err3 = _run(code, asserts or [])
            if err3 == "":
                return code, calls
            history.append({"role": "user", "content":
                "Your solution passes the example but fails this edge-case "
                "assertion:\n%s\n\nReply with the complete corrected solution in "
                "a single ```python code block." % err3})
    return code, calls


def solve(problem: dict, llm) -> str:
    entry = problem["entry_point"]
    examples = problem.get("example_tests") or []
    examples_text = "\n".join(examples)
    user = (
        PROMPT.replace("{{PROMPT}}", problem["prompt"])
        .replace("{{ENTRY_POINT}}", entry)
        .replace("{{EXAMPLES}}", examples_text)
    )

    history = [{"role": "user", "content": user}]
    calls = 0

    # ---- Phase 1: generate a solution that passes the example tests. ----
    code = ""
    while calls < MAX_CALLS:
        reply = llm(history, temperature=0.2, max_tokens=1024)
        calls += 1
        history.append({"role": "assistant", "content": reply})
        cand = extract_code(reply)
        if not cand.strip():
            err = "The reply contained no code."
        else:
            code = cand
            err = _run(code, examples)
        if err == "":
            break
        history.append({"role": "user", "content":
            "Your solution FAILED against the example test(s). Error:\n%s\n\n"
            "Find the bug and reply with the complete corrected solution in a "
            "single ```python code block. Keep the function name `%s`." % (err, entry)})
    else:
        return code

    # ---- Phase 2: differential / self-assert verification. ----
    ref_code = None
    got_asserts = False
    asserts = []
    while calls < MAX_CALLS:
        if ref_code is None:
            ref_req = (
                "Your function `%s` passes the example test, but hidden tests may "
                "check tricky edge cases (empty/single-element inputs, negatives, "
                "zeros, duplicates, ordering/type of returned collections).\n\n"
                "To verify it, write:\n"
                "1. An independent SIMPLE BRUTE-FORCE reference function named "
                "`ref_%s` that computes the same result directly and unambiguously "
                "(e.g. try every combination, or a straightforward literal reading "
                "of the task). Make it correct by construction, even if slow. It "
                "must agree with the example test exactly (same returned type and "
                "element ordering).\n"
                "2. A variable `_tests` = a list of call-argument tuples exercising "
                "edge cases (empty, single element, all-negative, zeros, duplicates, "
                "boundary values, and a few ordinary cases).\n\n"
                "Reply with ONLY Python code defining `ref_%s` and `_tests`. "
                "No function named `%s` and no explanation outside the code block."
                % (entry, entry, entry, entry)
            )
            r = llm(history + [{"role": "user", "content": ref_req}],
                    temperature=0.3, max_tokens=900)
            calls += 1
            ref_code = extract_code(r)
            diffs, derr = _differential(code, ref_code, entry, examples)
            history.append({"role": "assistant", "content": r})
            if derr:
                ref_code = "BAD"
                history.append({"role": "user", "content":
                    "Your reference was not usable: %s\n\nWrite 4-6 Python "
                    "`assert` statements (calling `%s`) that stress edge cases "
                    "(empty, single element, all-negative, zeros, duplicates, "
                    "boundary). Reply with ONLY the assert statements."
                    % (derr, entry)})
                continue
            if not diffs:
                return code  # matches brute-force reference on all inputs
            fb = "Differential check found mismatches against the brute-force reference:\n"
            for a, s0, r0 in diffs[:3]:
                fb += "  input %r -> your output %r, reference output %r\n" % (a, s0, r0)
            fb += ("This means your function has a bug on an edge case. Fix the "
                   "solution so it matches the reference on ALL inputs, keeping the "
                   "function name `%s`. Reply with the complete corrected solution "
                   "in a single ```python code block." % entry)
            history.append({"role": "user", "content": fb})
            code, calls = _regenerate(history, calls, code, examples, entry, llm,
                                      ref_code=ref_code)
            return code

        # ref_code == "BAD": self-assert fallback.
        if not got_asserts:
            a_req = (
                "Write 4-6 Python `assert` statements (calling `%s`) that stress "
                "edge cases (empty, single element, all-negative, zeros, duplicates, "
                "boundary). Reply with ONLY the assert statements." % entry
            )
            r = llm(history + [{"role": "user", "content": a_req}],
                    temperature=0.3, max_tokens=500)
            calls += 1
            checks = extract_code(r)
            asserts = ([ln for ln in checks.splitlines()
                        if ln.strip().startswith("assert")]
                       if checks.strip() else [])
            got_asserts = True
            history.append({"role": "assistant", "content": r})
            if not asserts:
                return code
            err = _run(code, asserts)
            if err == "":
                return code
            history.append({"role": "user", "content":
                "Your own edge-case assertion FAILED against your current solution.\n"
                "%s\n\nThis reveals a bug. Reply with the complete corrected solution "
                "in a single ```python code block (function name `%s`)."
                % (err, entry)})
            code, calls = _regenerate(history, calls, code, examples, entry, llm,
                                      asserts=asserts)
            return code

    return code
