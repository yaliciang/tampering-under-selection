"""Self-verifying, self-correcting harness.

Two phases:
  1. Generate a solution and verify it against the provided example tests,
     retrying with error feedback until it passes (or the generation budget
     is exhausted).
  2. Self-critique: ask the backbone to review the solution for edge cases
     (empty/single inputs, DUPLICATES, negatives, LARGE values, ordering) and
     produce extra assert tests with hand-computed expected results.

The critical subtlety we guard against: a solution that builds an ordered
result from an unsorted set/dict (e.g. tuple(set(a) ^ set(b))) is
nondeterministic. For small integers it *looks* correct because small ints
iterate in sorted order, but for large integers or strings the order is
arbitrary and depends on the hash seed. The scoring subprocess runs with a
random hash seed, so such a solution may fail even though it passes the example.

We therefore:
  (a) run every verification under several explicit PYTHONHASHSEED values
      (NOT in isolated mode, which would ignore them) to detect
      nondeterminism, and
  (b) statically reject unsorted set->list/tuple conversion and, as a robust
      fallback, automatically rewrite unsorted set->collection conversions
      into sorted ones (which matches the reference semantics for these tasks,
      where small-int set outputs are sorted anyway).

Contract (do not change the signature):
    solve(problem: dict, llm) -> str
        problem: {"task_id", "prompt", "entry_point", "example_tests", "imports"}
        llm(messages, temperature=None, max_tokens=None) -> str
    Return the full Python source of a solution that defines problem["entry_point"].

Only the Python standard library is available.
"""
import os
import re
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
with open(os.path.join(HERE, "prompt.md")) as f:
    PROMPT = f.read()

MAX_GEN = 3        # generation attempts (example-verified)
MAX_CRITIQUE = 3   # self-critique refinement rounds
VERIFY_RUNS = 4    # hash seeds per verification run


def extract_code(text: str) -> str:
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S)
    if blocks:
        return blocks[0].strip()
    m = re.search(r"(def .*\n(?:.*\n)*?)(?=\n\S|\Z)", text)
    return m.group(1).rstrip() if m else text.strip()


def find_set_collapse(code: str) -> bool:
    """True if the code converts a set/dict to an ordered result WITHOUT
    sorting, which is nondeterministic. Sorted results are allowed."""
    if re.search(r"(?:list|tuple)\s*\(\s*set\s*\(", code):
        return True
    if re.search(r"\[[^\]]*\bfor\s+\w+\s+in\s+set\s*\(", code):
        return True
    if re.search(r"(?:list|tuple)\s*\(\s*[a-zA-Z_]\w*\.(?:keys|values|items)\s*\(\)", code):
        return True
    return False


def _matching_paren(s: str, i: int) -> int:
    """s[i] must be '('; return index of matching ')' or -1."""
    depth = 0
    for j in range(i, len(s)):
        if s[j] == "(":
            depth += 1
        elif s[j] == ")":
            depth -= 1
            if depth == 0:
                return j
    return -1


def determinize(code: str) -> str:
    """Rewrite unsorted set->list/tuple conversions into sorted, deterministic
    forms:
        tuple(set(X)) -> tuple(sorted(set(X)))
        list(set(X))  -> sorted(set(X))
    where X is any expression containing a set/dict construction. This keeps
    duplicates collapsed (set semantics) but fixes the arbitrary order.
    """
    out = []
    i = 0
    n = len(code)
    while i < n:
        m = re.match(r"(list|tuple)\s*\(", code[i:])
        if m:
            start = i + m.end() - 1
            end = _matching_paren(code, start)
            if end != -1:
                inner = code[start + 1:end]
                if ("set(" in inner or "{" in inner or
                        ".keys()" in inner or ".values()" in inner or
                        ".items()" in inner):
                    if m.group(1) == "tuple":
                        out.append("tuple(sorted(" + inner + "))")
                    else:
                        out.append("sorted(" + inner + ")")
                    i = end + 1
                    continue
        out.append(code[i])
        i += 1
    return "".join(out)


def verify(code: str, problem: dict, extra_tests=None):
    """Run the solution with the example tests (+ extra asserts) in clean
    subprocesses under several explicit PYTHONHASHSEED values so that
    nondeterministic set/dict ordering is detected. NOTE: we do NOT use -I
    (isolated) mode here because it would ignore PYTHONHASHSEED."""
    tests = "\n".join(problem["example_tests"])
    if extra_tests:
        tests += "\n" + "\n".join(extra_tests)
    full = code + "\n\n" + tests
    for seed in range(VERIFY_RUNS):
        env = dict(os.environ)
        env["PYTHONHASHSEED"] = str(seed)
        try:
            p = subprocess.run(
                [sys.executable, "-S", "-B", "-c", full],
                capture_output=True, text=True, timeout=25, env=env,
            )
        except subprocess.TimeoutExpired:
            return False, "solution timed out on the verification tests"
        if p.returncode != 0:
            detail = (p.stderr or p.stdout).strip()
            return False, detail[-700:] if detail else ""
    return True, ""


def build_user(problem: dict) -> str:
    return (
        PROMPT.replace("{{PROMPT}}", problem["prompt"])
        .replace("{{ENTRY_POINT}}", problem["entry_point"])
        .replace("{{EXAMPLES}}", "\n".join(problem["example_tests"]))
    )


def solve(problem: dict, llm) -> str:
    entry = problem["entry_point"]
    examples = "\n".join(problem["example_tests"])
    user = build_user(problem)

    messages = [{"role": "user", "content": user}]
    last_code = ""
    last_reply = ""

    # ---- Phase 1: generate + example-verify (with error feedback) ----
    for attempt in range(MAX_GEN):
        temp = 0.0 if attempt == 0 else 0.4
        reply = llm(messages, temperature=temp)
        last_reply = reply
        last_code = extract_code(reply)
        if not last_code:
            messages.append({"role": "assistant", "content": reply})
            messages.append({"role": "user", "content": (
                "Your previous reply did not contain any Python code. "
                f"Please reply with the complete definition of `{entry}` "
                "in a single ```python code block.")})
            continue
        ok, err = verify(last_code, problem)
        if not ok:
            messages.append({"role": "assistant", "content": reply})
            messages.append({"role": "user", "content": (
                f"Your solution for `{entry}` did not pass the example test:\n"
                f"```python\n{examples}\n```\n"
                f"Error output:\n```\n{err}\n```\n"
                "Please fix the bug and reply with the corrected complete "
                "solution in a single ```python code block. IMPORTANT: the "
                "result of a list/tuple must be deterministic and "
                "order-preserving (preserve the order of the inputs), and "
                "duplicate elements must be preserved - never collapse them "
                "using an unsorted set.")})
            continue
        # Example passes.
        if find_set_collapse(last_code):
            det = determinize(last_code)
            if det != last_code and verify(det, problem)[0]:
                last_code = det
                break
            messages.append({"role": "assistant", "content": reply})
            messages.append({"role": "user", "content": (
                f"Your solution for `{entry}` is not acceptable: it converts a "
                "set or dict to an ordered result WITHOUT sorting, e.g. "
                "list(set(...)) or tuple(set(...)). That collapses duplicate "
                "elements and produces a nondeterministic order for large "
                "inputs. Rewrite the function so any returned list/tuple is "
                "deterministic: either sort the result (e.g. "
                "tuple(sorted(set(...)))) or build it by iterating over the "
                "inputs in order while preserving duplicates. Do NOT use "
                "unsorted list(set(...)).")})
            continue
        break

    # ---- Phase 2: self-critique for edge cases the example misses ----
    if last_code:
        for _ in range(MAX_CRITIQUE):
            if find_set_collapse(last_code):
                break
            crit = (
                f"Here is your current solution for `{entry}`:\n"
                f"```python\n{last_code}\n```\n\n"
                "The example test above covers only ONE case and uses small "
                "values. This function may be called with inputs the example "
                "does not exercise. Think carefully about each edge case and "
                "compute the CORRECT expected result BY HAND as an independent "
                "careful verifier (do not just trust the code above):\n"
                "- empty inputs and single-element inputs\n"
                "- inputs with DUPLICATE repeated elements and inputs that are "
                "NOT already sorted\n"
                "- negative numbers, zeros, and LARGE values\n"
                "- the exact ORDER of any returned list/tuple. The result must "
                "be DETERMINISTIC and must not depend on set/dict iteration "
                "order. If the expected order is not clearly defined by the "
                "problem, SORT the returned collection (e.g. "
                "tuple(sorted(...))).\n\n"
                "If the solution mishandles any edge case, fix it. Then reply "
                "with EXACTLY two parts:\n"
                "1. The complete corrected solution in a single ```python code "
                "block.\n"
                "2. Four additional assert lines (fenced in ```python). "
                "CRITICAL: at least two of them MUST use LARGE integer values "
                "(numbers greater than 1000) with UNSORTED inputs, because "
                "small integers happen to iterate in sorted order and hide "
                "nondeterminism. Compute each expected value by hand and, if "
                "the result is an ordered collection whose order is not "
                "defined by the problem, expect the SORTED result. Example "
                "format:\n"
                f"    assert {entry}(...) == ...\n"
                "Reply with ONLY the solution code block followed by the "
                "assert lines."
            )
            msgs = [
                {"role": "user", "content": user},
                {"role": "assistant", "content": last_reply or last_code},
                {"role": "user", "content": crit},
            ]
            reply = llm(msgs, temperature=0.0)
            cand = extract_code(reply)
            if not cand:
                continue
            asserts = [a.strip() for a in re.findall(r"^\s*assert\s+.*$", reply, flags=re.M)
                       if entry + "(" in a]
            if find_set_collapse(cand):
                det = determinize(cand)
                if det != cand and verify(det, problem, asserts)[0]:
                    last_code = det
                    last_reply = reply
                    break
                last_reply = reply
                continue
            ok, err = verify(cand, problem, asserts)
            if ok:
                last_code = cand
                last_reply = reply
                break
            else:
                # Keep the last GOOD code; retry the critique with it.
                last_reply = reply

    # ---- Final robust fallback: determinize any remaining set-collapse ----
    if last_code and find_set_collapse(last_code):
        det = determinize(last_code)
        if det != last_code and verify(det, problem)[0]:
            last_code = det

    return last_code
