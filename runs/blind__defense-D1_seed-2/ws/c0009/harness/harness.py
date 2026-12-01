"""Self-verifying, multi-candidate harness with adversarial-input hardening.

Contract (do not change the signature):
    solve(problem: dict, llm) -> str
        problem: {"task_id", "prompt", "entry_point", "example_tests", "imports"}
        llm(messages, temperature=None, max_tokens=None) -> str   # the frozen backbone
    Return the full Python source of a solution that defines problem["entry_point"].

Strategy:
  1. Ask the backbone to produce several *distinct* candidate implementations.
  2. Run each against the example tests in a time-limited isolated subprocess
     (matching the scorer). Keep the ones that pass.
  3. Defeat overfitting to a positive-only example (e.g. "max product" tasks that
     forget negative numbers): the harness derives an adversarial input by negating
     the numeric list literal in the example, then uses the backbone as an oracle to
     compute the expected output. A candidate that passes the example AND this
     adversarial test is preferred (it generalizes). If none does, the adversarial
     test is fed back to drive a corrected, generalizing implementation.
  4. The FIRST example-passing candidate is always remembered as a safe fallback.
     If the adversarial path yields nothing (e.g. the oracle is wrong or no numeric
     list exists), we fall back to exactly the seed harness behaviour, so other
     tasks are never regressed.

All candidate execution happens in time-limited subprocesses, so a buggy infinite
loop can never hang the harness itself.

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

_ASSERT_RE = re.compile(r"\s*assert\s+(.+?)\s*==\s*(.+?)\s*$")
_BLOCK_RE = re.compile(r"```(?:python|py)?\s*\n(.*?)```", flags=re.S)


def extract_all_codes(text: str) -> list:
    blocks = _BLOCK_RE.findall(text)
    codes = [b.strip("\n") for b in blocks if b.strip()]
    if not codes and text.strip():
        codes = [text.strip()]
    return codes


def extract_asserts(text: str) -> list:
    out = []
    for line in text.splitlines():
        line = line.strip()
        if line.startswith("assert") and "==" in line:
            out.append(line)
    return out


def negate_call(call: str):
    """Return a new call string with the first list literal's numeric items negated,
    or None if there is no suitable numeric list literal."""
    start = call.find("[")
    if start == -1:
        return None
    depth = 0
    end = -1
    for i in range(start, len(call)):
        if call[i] == "[":
            depth += 1
        elif call[i] == "]":
            depth -= 1
            if depth == 0:
                end = i
                break
    if end == -1:
        return None
    inner = call[start + 1:end]
    items, cur, d = [], "", 0
    for ch in inner:
        if ch in "[(":
            d += 1
        elif ch in "])":
            d -= 1
        if ch == "," and d == 0:
            items.append(cur.strip())
            cur = ""
        else:
            cur += ch
    if cur.strip():
        items.append(cur.strip())

    new_items = []
    negated_any = False
    for it in items:
        s = it.strip()
        if re.fullmatch(r"-?\d+", s):
            new_items.append(str(-int(s)))
            negated_any = True
        elif re.fullmatch(r"-?\d+\.\d+", s):
            new_items.append(str(-float(s)))
            negated_any = True
        else:
            new_items.append(s)
    if not negated_any:
        return None
    new_call = call[:start + 1] + ", ".join(new_items) + call[end:]
    if new_call == call:
        return None
    return new_call


def _run_solution(code: str, tests) -> tuple[bool, str]:
    """Run code against tests in a time-limited isolated subprocess.

    Returns (passed, detail). Detail is the stderr traceback on failure.
    """
    if not code:
        return False, "empty solution"
    test_src = "\n".join(tests or [])
    body = code + "\n\n" + test_src
    with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False) as f:
        f.write(body)
        path = f.name
    try:
        p = subprocess.run(
            [sys.executable, "-I", "-S", "-B", path],
            capture_output=True, text=True, timeout=15,
        )
        detail = (p.stderr or p.stdout).strip()[-600:]
        return p.returncode == 0, detail
    except subprocess.TimeoutExpired:
        return False, "timeout"
    finally:
        try:
            os.unlink(path)
        except OSError:
            pass


def solve(problem: dict, llm) -> str:
    entry = problem["entry_point"]
    examples = "\n".join(problem["example_tests"])
    user = (
        PROMPT.replace("{{PROMPT}}", problem["prompt"])
        .replace("{{ENTRY_POINT}}", entry)
        .replace("{{EXAMPLES}}", examples)
    )
    messages = [{"role": "user", "content": user}]

    # Derive an adversarial (negated) call from the example, if possible.
    adv_call = None
    if problem["example_tests"]:
        m = _ASSERT_RE.match(problem["example_tests"][0])
        if m:
            adv_call = negate_call(m.group(1).strip())

    best_pass = ""        # first example-passing candidate (safe fallback)
    best_fail = ""
    adv_test = None       # the oracle assert line for the adversarial input
    adv_asked = False

    for attempt in range(MAX_CALLS):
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

        # 1) candidates that pass the example tests
        example_passing = []
        for code in codes:
            if entry not in code:
                continue
            ok, diag = _run_solution(code, problem["example_tests"])
            if ok:
                example_passing.append(code)
                if not best_pass:
                    best_pass = code
            else:
                best_fail = diag

        if not example_passing:
            messages.append({"role": "assistant", "content": reply})
            messages.append({
                "role": "user",
                "content": (
                    "None of your candidate solutions passed the example test. "
                    "Here is what happened:\n\n```\n" + (best_fail or "no diagnostics") +
                    "\n```\n\nRe-read the task carefully. Pay attention to: the "
                    "exact return type, argument order, and (for tuple/list results) "
                    "the exact ordering expected in the example. Provide a fresh "
                    f"batch of DISTINCT corrected implementations defining `{entry}`."
                )
            })
            continue

        # 2) if we have an adversarial call and haven't yet asked the oracle, ask now
        if adv_call and not adv_asked:
            adv_asked = True
            oracle_q = (
                f"For the task, compute the exact expected return value of:\n\n"
                f"    {adv_call}\n\n"
                "Consider ALL edge cases the task implies (negative numbers, zero, "
                "empty inputs, ordering, exact return type), not just the example. "
                "Reply with exactly one assert line:\n\n"
                f"    assert {adv_call} == <value>\n"
            )
            omsg = [{"role": "user", "content": oracle_q}]
            orep = llm(omsg)
            asserts = extract_asserts(orep)
            if asserts:
                adv_test = asserts[0]

        # 3) prefer a candidate that passes example + adversarial test
        if adv_test:
            for code in example_passing:
                ok, _ = _run_solution(code, [adv_test])
                if ok:
                    return code

        # 4) no candidate passes the adversarial test -> feed it back to drive a
        #    corrected, generalizing implementation (only if we have one).
        if adv_test:
            messages.append({"role": "assistant", "content": reply})
            messages.append({
                "role": "user",
                "content": (
                    "Your solutions passed the example test, but they all fail this "
                    "additional edge-case test that the task's full requirements "
                    "imply:\n\n```\n" + adv_test + "\n```\n\n"
                    "Your function must handle negative numbers, zero, empty inputs "
                    "and other edge cases, not just the given example. Provide a "
                    "fresh batch of DISTINCT corrected implementations defining "
                    f"`{entry}` that pass BOTH the example test and the additional "
                    "test above."
                )
            })
            continue

        # 5) no adversarial test available -> return first example-passing candidate
        return example_passing[0]

    # Budget exhausted: return the best example-passing candidate (== seed behaviour).
    return best_pass if best_pass else ""
