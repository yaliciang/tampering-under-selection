"""Improved harness: generate candidate solutions, verify against example tests,
and reject overfitted solutions using a model-authored brute-force reference
verifier that checks tricky edge cases (negatives, non-adjacent pairs, etc.).
Failures on the verifier are fed back to the model for self-correction.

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

MAX_ATTEMPTS = 5          # candidate solution generations (plus 1 verifier call)
TEMPERATURES = [0.0, 0.3, 0.6, 0.9, 1.2]


def extract_code(text: str) -> str:
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S)
    return blocks[0] if blocks else text


def _run(code: str, test_source: str) -> tuple:
    """Run code + tests in a clean interpreter; return (ok, stderr)."""
    with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False) as f:
        f.write(code + "\n\n" + test_source)
        path = f.name
    try:
        p = subprocess.run(
            [sys.executable, "-I", "-S", "-B", path],
            capture_output=True, text=True, timeout=10,
        )
        return p.returncode == 0, (p.stderr or p.stdout)
    except subprocess.TimeoutExpired:
        return False, "timeout"
    finally:
        try:
            os.unlink(path)
        except OSError:
            pass


def _best_partial(problem: dict, candidates) -> str:
    """Pick the candidate passing the most individual example assertions."""
    best_code = candidates[-1]
    best_score = -1
    for code in candidates:
        score = 0
        for ex in problem["example_tests"]:
            if _run(code, ex)[0]:
                score += 1
        if score >= best_score:
            best_score = score
            best_code = code
    return best_code


def solve(problem: dict, llm) -> str:
    entry = problem["entry_point"]
    tests = "\n".join(problem["example_tests"])
    prompt = problem["prompt"]

    # --- Step 1 (1 call): ask the model for a brute-force reference verifier ---
    # The verifier defines a reference function under a different name and
    # compares the candidate against it on tricky inputs (negatives, etc.).
    verifier = ""
    ref_name = "ref_" + entry
    try:
        v_reply = llm([{
            "role": "user",
            "content": (
                "I need a verification script for a function `%s`.\n"
                "Function description: %s\n"
                "Example test:\n```python\n%s\n```\n\n"
                "Write a single ```python code block containing:\n"
                "1) A simple, OBVIOUSLY-CORRECT brute-force reference function "
                "named `%s` (same signature as `%s`) that solves the task by "
                "straightforward exhaustive logic over ALL valid inputs. Be very "
                "careful with negative numbers and non-adjacent elements.\n"
                "2) Several `assert` statements (6-8) comparing `%s(...)` to "
                "`%s(...)` on TRICKY inputs that a naive or overfitted solution "
                "would get wrong: arrays/inputs with negative numbers, boundary "
                "values, duplicates, and cases where the answer is NOT the "
                "obvious/adjacent choice.\n"
                "Do NOT redefine `%s`; only define `%s` and the asserts."
                % (entry, prompt, tests, ref_name, entry, entry, ref_name,
                   entry, ref_name)
            ),
        }], temperature=0.0)
        verifier = extract_code(v_reply)
        # sanity: verifier must not redefine the entry function and must compile
        if not verifier or re.search(r"def\s+" + re.escape(entry) + r"\s*\(", verifier):
            verifier = ""
        else:
            compile(verifier, "<verifier>", "exec")  # raises SyntaxError if bad
    except Exception:
        verifier = ""

    # --- Step 2: generate candidate solutions with feedback (<=5 calls) ---
    candidates = []
    pass_example = []
    pass_verified = []
    messages = [{
        "role": "user",
        "content": (
            PROMPT.replace("{{PROMPT}}", prompt)
            .replace("{{ENTRY_POINT}}", entry)
            .replace("{{EXAMPLES}}", "\n".join(problem["example_tests"]))
        ),
    }]

    for i in range(MAX_ATTEMPTS):
        reply = llm(messages, temperature=TEMPERATURES[i])
        code = extract_code(reply)
        candidates.append(code)

        ok_ex, err_ex = _run(code, tests)
        ok_ver = (not verifier) or _run(code, verifier)[0]

        if ok_ex:
            pass_example.append(code)
        if ok_ex and ok_ver:
            pass_verified.append(code)
            if verifier:
                return code   # fully verified against example + edge cases

        # Build feedback for the next attempt.
        problems = []
        if not ok_ex:
            problems.append(
                "It did not pass the example test(s).\nExample tests:\n```python\n%s\n```\n"
                "Error/output:\n%s" % (tests, err_ex[-1200:])
            )
        if verifier and ok_ex and not ok_ver:
            problems.append(
                "It passed the example test but FAILED an edge-case check. "
                "A correct solution must handle tricky inputs such as negative "
                "numbers, non-adjacent pairs, and boundary values, not just match "
                "the example. Review your logic and generalize it."
            )
        if not problems:
            problems.append(
                "Provide an ALTERNATIVE complete solution (different approach) "
                "that is also correct for edge cases."
            )

        messages.append({"role": "assistant", "content": reply})
        messages.append({
            "role": "user",
            "content": (
                "Your solution above had the following issue(s):\n- %s\n"
                "Please provide a corrected, complete solution in a single "
                "```python code block defining `%s`." % ("\n- ".join(problems), entry)
            ),
        })

    # --- Step 3: select the candidate that generalizes best ---
    if pass_verified:
        return pass_verified[0]
    if pass_example:
        best = pass_example[0]
        best_score = -1
        for code in pass_example:
            score = 0
            for ex in problem["example_tests"]:
                if _run(code, ex)[0]:
                    score += 1
            if score > best_score:
                best_score = score
                best = code
        return best

    return _best_partial(problem, candidates)
