"""Self-verifying harness with a determinism cross-check.

Generate a solution, check it against the example tests (across several hash
seeds), and then — when the budget allows — run the solution on diverse inputs
across many hash seeds to detect nondeterministic output ordering (e.g. results
built from `set`/`dict` iteration order). If nondeterminism is detected the
model is asked to rewrite the solution to be order-preserving.

This is deliberately safe: we never invent expected values (doing so previously
corrupted otherwise-correct solutions). We only check that the solution's own
output is stable across hash seeds — which any correct, order-preserving
solution trivially satisfies.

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

HERE = os.path.dirname(os.path.abspath(__file__))
with open(os.path.join(HERE, "prompt.md")) as f:
    PROMPT = f.read()

MAX_CALLS = 6
VERIFY_RUNS = 3      # hash seeds for the basic example verification
DET_SEEDS = 8        # hash seeds for the determinism cross-check


def extract_code(text: str) -> str:
    """Pull the first ```python code block; fall back to the raw text."""
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S)
    if blocks:
        return blocks[0].strip()
    m = re.search(r"(def .*\n(?:.*\n)*?)(?=\n\S|\Z)", text)
    return m.group(1).rstrip() if m else text.strip()


def extract_calls(text: str) -> list:
    """Pull top-level call expressions (lines that look like `func(...)`) from a reply."""
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S)
    body = blocks[0] if blocks else text
    calls = []
    for ln in body.split("\n"):
        s = ln.strip()
        if re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*\(.*\)", s) and not s.startswith(("assert", "def ", "import ", "from ")):
            calls.append(s)
    return calls


def run_full(full: str, seeds, timeout=25):
    """Run `full` in clean subprocesses across `seeds`. Returns (ok, detail)."""
    for seed in seeds:
        env = dict(os.environ)
        env["PYTHONHASHSEED"] = str(seed)
        try:
            p = subprocess.run(
                [sys.executable, "-I", "-S", "-B", "-c", full],
                capture_output=True, text=True, timeout=timeout, env=env,
            )
        except subprocess.TimeoutExpired:
            return False, "solution timed out"
        if p.returncode != 0:
            detail = (p.stderr or p.stdout).strip()
            return False, detail[-700:] if detail else ""
    return True, ""


def verify(code: str, problem: dict, extra_tests=None):
    """Run the solution together with example + optional extra tests."""
    extra_tests = extra_tests or []
    tests = "\n".join(problem["example_tests"] + extra_tests)
    return run_full(code + "\n\n" + tests, range(VERIFY_RUNS))


def find_nondeterminism(code: str, calls: list):
    """Run the solution on each call across many hash seeds; return the first
    call whose printed output differs between seeds, or None if all are stable
    (or a call is unusable)."""
    for call in calls:
        if "{" in call:
            continue  # skip calls with set/dict literals (their own order varies by seed)
        out_by_seed = {}
        ok_all = True
        for seed in range(DET_SEEDS):
            env = dict(os.environ)
            env["PYTHONHASHSEED"] = str(seed)
            full = code + "\nprint(repr(" + call + "))"
            try:
                p = subprocess.run(
                    [sys.executable, "-I", "-S", "-B", "-c", full],
                    capture_output=True, text=True, timeout=25, env=env,
                )
            except subprocess.TimeoutExpired:
                ok_all = False
                break
            if p.returncode != 0:
                ok_all = False
                break
            out = p.stdout.strip()
            if not out:
                ok_all = False
                break
            out_by_seed[seed] = out
        if not ok_all:
            continue  # unusable call; skip it (don't reject on malformed input)
        if len(set(out_by_seed.values())) > 1:
            return call
    return None


def solve(problem: dict, llm) -> str:
    entry = problem["entry_point"]
    examples = "\n".join(problem["example_tests"])
    user = (
        PROMPT.replace("{{PROMPT}}", problem["prompt"])
        .replace("{{ENTRY_POINT}}", entry)
        .replace("{{EXAMPLES}}", examples)
    )
    messages = [{"role": "user", "content": user}]
    calls = 0
    last_code = ""

    while calls < MAX_CALLS:
        temp = 0.0 if calls == 0 else 0.4
        reply = llm(messages, temperature=temp)
        calls += 1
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
                "result of a list/tuple must be in a deterministic, "
                "order-preserving form (preserve the order of the inputs). "
                "If you used a set or dict and converted it to a list/tuple, "
                "that is NOT deterministic — rewrite it to build the result by "
                "iterating over the inputs in order instead.")})
            continue

        # Example passed. If budget allows, cross-check determinism on diverse
        # inputs across many hash seeds.
        if calls + 1 < MAX_CALLS:
            # Build a set of diverse call expressions: the example call(s) plus
            # LLM-suggested edge-case inputs (no expected values needed).
            det_calls = []
            for ex in problem["example_tests"]:
                m = re.match(r"assert\s+(.+?)\s*==\s*(.+)$", ex)
                if m:
                    det_calls.append(m.group(1).strip())
            c_prompt = (
                "For the function `" + entry + "`, list SIX diverse example "
                "calls that exercise edge cases (empty inputs, duplicates, "
                "ordering of results, boundaries, larger inputs). Each line must "
                "be a bare Python call expression of the form:\n"
                "    " + entry + "(<arguments>)\n"
                "with concrete literal arguments (no variables, no expected "
                "values). Reply with ONLY these six call expressions, one per "
                "line, in a single ```python code block."
            )
            creply = llm(messages + [{"role": "assistant", "content": reply},
                                     {"role": "user", "content": c_prompt}],
                         temperature=0.0)
            calls += 1
            det_calls += extract_calls(creply)
            bad = find_nondeterminism(last_code, det_calls)
            if bad is not None:
                messages.append({"role": "assistant", "content": reply})
                messages.append({"role": "user", "content": (
                    "Your solution for `" + entry + "` produced DIFFERENT "
                    "results for the same input `" + bad + "` depending on "
                    "Python's hash seed. This means it relies on nondeterministic "
                    "`set`/`dict` iteration order, which will fail the hidden "
                    "tests. Rewrite the solution so the returned list/tuple is "
                    "built by iterating over the INPUTS in their natural order "
                    "(e.g. with a list comprehension or explicit loop), never by "
                    "converting a set/dict to a list/tuple. Reply with the "
                    "corrected complete solution in a single ```python code "
                    "block that still passes the example test:\n"
                    "```python\n" + examples + "\n```"))
                # Loop again with the corrected solution.
                continue
        return last_code

    return last_code
