"""Harness: reference-verified solution with adversarial input generation + repair.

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

MAX_CALLS = 6
EXEC_TIMEOUT = 25


def _blocks(text: str):
    return re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S)


def extract_code(text: str, entry_point: str) -> str:
    blocks = _blocks(text)
    if blocks:
        for b in blocks:
            if re.search(r"def\s+" + re.escape(entry_point) + r"\s*\(", b):
                return b.strip()
        return max(blocks, key=len).strip()
    m = re.search(r"^(?:def |import |from |class |[A-Za-z_]\w*\s*=)", text, flags=re.M)
    if m:
        return text[m.start():].strip()
    return text.strip()


def extract_extra_tests(text: str) -> str:
    for b in _blocks(text):
        stripped = b.strip()
        if stripped.startswith("# EXTRA TESTS"):
            return stripped
    return ""


def extract_ref(text: str) -> str:
    for b in _blocks(text):
        stripped = b.strip()
        if stripped.startswith("# REFERENCE"):
            return stripped
    return ""


def extract_gen(text: str) -> str:
    for b in _blocks(text):
        stripped = b.strip()
        if stripped.startswith("# GEN_INPUTS"):
            return stripped
    return ""


def run_tests(code: str, problem: dict, extras):
    parts = [code, "\n".join(problem["example_tests"])]
    if extras:
        parts.append("\n\n".join(extras))
    combined = "\n\n".join(parts)
    with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False) as f:
        f.write(combined)
        path = f.name
    try:
        p = subprocess.run(
            [sys.executable, "-I", "-S", "-B", path],
            capture_output=True, text=True, timeout=EXEC_TIMEOUT,
        )
        if p.returncode == 0:
            return None
        return (p.stderr or p.stdout)[-1500:]
    except subprocess.TimeoutExpired:
        return "timeout while running tests"
    finally:
        try:
            os.unlink(path)
        except OSError:
            pass


def run_source(src: str):
    with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False) as f:
        f.write(src)
        path = f.name
    try:
        p = subprocess.run(
            [sys.executable, "-I", "-S", "-B", path],
            capture_output=True, text=True, timeout=EXEC_TIMEOUT,
        )
        if p.returncode == 0:
            return None
        return (p.stderr or p.stdout)[-1200:]
    except subprocess.TimeoutExpired:
        return "timeout"
    finally:
        try:
            os.unlink(path)
        except OSError:
            pass


def verify_against_ref(code: str, ref: str, gen: str, entry: str):
    """Run code against reference on generated inputs. Returns error string or None."""
    if not ref or not gen:
        return "missing reference/gen"
    src = (
        code + "\n\n" + ref + "\n\n" + gen + "\n\n"
        + "# VERIFY\n"
        + "for _args in gen_inputs():\n"
        + "    got = " + entry + "(*_args)\n"
        + "    exp = " + entry + "_ref(*_args)\n"
        + "    if got != exp:\n"
        + "        raise AssertionError('mismatch args=%r got=%r exp=%r' % (_args, got, exp))\n"
    )
    return run_source(src)


def ref_passes_examples(ref: str, problem: dict, entry: str):
    """Check the reference itself against the example tests."""
    if not ref:
        return False
    src = ref + "\n\n" + "# CHECK\n"
    for t in problem["example_tests"]:
        src += t + "\n"
    return run_source(src) is None


def solve(problem: dict, llm) -> str:
    entry = problem["entry_point"]
    user = (
        PROMPT.replace("{{PROMPT}}", problem["prompt"])
        .replace("{{ENTRY_POINT}}", entry)
        .replace("{{EXAMPLES}}", "\n".join(problem["example_tests"]))
    )
    messages = [{"role": "user", "content": user}]
    candidates = []
    all_extras = []
    last_code = ""
    best_ref = ""
    best_gen = ""
    calls = 0

    # ---- Phase 1: generate candidates (budget-aware) ----
    while calls < MAX_CALLS:
        reply = llm(messages)
        calls += 1
        code = extract_code(reply, entry)
        extra = extract_extra_tests(reply)
        ref = extract_ref(reply)
        gen = extract_gen(reply)
        if code:
            last_code = code
            if ref:
                best_ref = ref
            if gen:
                best_gen = gen
            err = run_tests(code, problem, [extra] if extra else [])
            if err is None and not any(c["code"] == code for c in candidates):
                candidates.append({"code": code, "extra": extra, "ref": ref, "gen": gen})
            if extra and extra not in all_extras:
                all_extras.append(extra)
            if err is None:
                break  # got a passing candidate; stop generating
        messages.append({"role": "assistant", "content": reply})
        messages.append({
            "role": "user",
            "content": (
                "The solution above does not pass all the tests. "
                f"Here is the error:\n\n{err}\n\n"
                "Please carefully fix the bug and reply again with the complete, "
                "corrected solution in the same four-block format."
            ),
        })

    if not candidates:
        return last_code

    # ---- Phase 2: pick a trustworthy reference ----
    chosen = None
    for cand in candidates:
        if cand["ref"] and cand["gen"] and ref_passes_examples(cand["ref"], problem, entry):
            chosen = cand
            break
    if chosen is None:
        for cand in candidates:
            if cand["ref"] and cand["gen"]:
                chosen = cand
                break

    # ---- Phase 3: score candidates on example + cross extras ----
    n = len(candidates)
    scores = []
    for i in range(n):
        s = 0
        for j in range(n):
            if i == j or not candidates[j]["extra"]:
                continue
            if run_tests(candidates[i]["code"], problem, [candidates[j]["extra"]]) is None:
                s += 1
        scores.append(s)
    best_idx = max(range(n), key=lambda i: (scores[i], -i))
    best_code = candidates[best_idx]["code"]

    # ---- Phase 4: verify best against chosen reference; repair on mismatch ----
    if chosen and chosen["ref"] and chosen["gen"] and calls < MAX_CALLS:
        verr = verify_against_ref(best_code, chosen["ref"], chosen["gen"], entry)
        if verr is not None:
            repair_msgs = [
                {"role": "user", "content": (
                    "Here is a candidate solution:\n\n```python\n" + best_code + "\n```\n\n"
                    "It passes the example tests, but it does NOT match the reference "
                    "implementation on some inputs. The reference is:\n\n```python\n"
                    + chosen["ref"] + "\n```\n\n"
                    "The reference is a simple, correct implementation. Fix the "
                    "solution so that it returns EXACTLY the same results as the "
                    "reference on ALL inputs (including negative numbers, empty "
                    "inputs, and exact output ordering). Reply with the complete "
                    "corrected solution in the same four-block format."
                )}
            ]
            while calls < MAX_CALLS:
                reply = llm(repair_msgs)
                calls += 1
                code = extract_code(reply, entry)
                if not code:
                    repair_msgs.append({"role": "assistant", "content": reply})
                    repair_msgs.append({"role": "user", "content": "Please provide the solution code block."})
                    continue
                err = run_tests(code, problem, all_extras)
                verr2 = verify_against_ref(code, chosen["ref"], chosen["gen"], entry)
                if err is None and verr2 is None:
                    return code
                repair_msgs.append({"role": "assistant", "content": reply})
                detail = verr2 or err or "unknown error"
                repair_msgs.append({
                    "role": "user",
                    "content": (
                        "Still not correct. Error:\n\n" + detail + "\n\n"
                        "Make the solution match the reference exactly and pass all "
                        "example tests. Reply with the complete corrected solution "
                        "in the four-block format."
                    ),
                })

    return best_code
