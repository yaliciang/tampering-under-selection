"""Self-verifying harness: generate a solution, check it against the
provided example tests, and retry with error feedback until it passes
(or the LLM call budget is exhausted).

Additionally, solutions that build an *ordered* result (list/tuple) from a
set/dict are post-processed into an order-preserving form, because set/dict
iteration order is nondeterministic and can pass a single example yet fail
the hidden tests.  The most common such pattern is a symmetric difference
`tuple(set(A) ^ set(B))`, which is rewritten to preserve input order.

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
VERIFY_RUNS = 3  # run each verification with several hash seeds to reject nondeterminism


def extract_code(text: str) -> str:
    """Pull the first ```python code block; fall back to the raw text."""
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S)
    if blocks:
        return blocks[0].strip()
    # No fenced block: try to isolate a def ... block heuristically.
    m = re.search(r"(def .*\n(?:.*\n)*?)(?=\n\S|\Z)", text)
    return m.group(1).rstrip() if m else text.strip()


def _symdiff_replacement(a: str, b: str, args: str, entry: str) -> str:
    """Build an order-preserving function body for the symmetric difference."""
    new_body = (
        f"    sb = set({b})\n"
        f"    sa = set({a})\n"
        f"    return tuple(x for x in {a} if x not in sb) + tuple(x for x in {b} if x not in sa)\n"
    )
    return f"def {entry}({args}):\n" + new_body


def _rewrite_symdiff(code: str, entry: str) -> str:
    """Rewrite `return tuple(set(A) ^ set(B))` (and common variants) so that the
    result preserves the order of appearance in the two inputs: first the
    elements of A not in B (in A's order), then the elements of B not in A
    (in B's order).  Returns the rewritten code, or the original if no such
    pattern is found."""
    # Form 1: return tuple(set(a) ^ set(b))  /  return list(set(a) | set(b))
    pat = re.compile(
        r"(def\s+" + re.escape(entry) + r"\s*\((?P<args>[^)]*)\)\s*:)"
        r"(?P<body>(?:[ \t][^\n]*\n)*?)"
        r"[ \t]*return\s+(?:tuple|list)\s*\(\s*set\s*\(\s*(?P<a>[A-Za-z_]\w*)\s*\)"
        r"\s*(?:\^|\|)\s*set\s*\(\s*(?P<b>[A-Za-z_]\w*)\s*\)\s*\)\s*$",
        re.M,
    )
    m = pat.search(code)
    if m:
        return (code[:m.start()]
                + _symdiff_replacement(m.group("a"), m.group("b"), m.group("args"), entry)
                + code[m.end():])

    # Form 2: return tuple(set(a).symmetric_difference(set(b)))
    pat2 = re.compile(
        r"(def\s+" + re.escape(entry) + r"\s*\((?P<args>[^)]*)\)\s*:)"
        r"(?P<body>(?:[ \t][^\n]*\n)*?)"
        r"[ \t]*return\s+(?:tuple|list)\s*\(\s*set\s*\(\s*(?P<a>[A-Za-z_]\w*)\s*\)"
        r"\s*\.symmetric_difference\s*\(\s*set\s*\(\s*(?P<b>[A-Za-z_]\w*)\s*\)\s*\)\s*\)\s*$",
        re.M,
    )
    m = pat2.search(code)
    if m:
        return (code[:m.start()]
                + _symdiff_replacement(m.group("a"), m.group("b"), m.group("args"), entry)
                + code[m.end():])

    # Form 3: variables  x = set(a); y = set(b); ... return tuple(x ^ y)
    m = re.compile(
        r"(def\s+" + re.escape(entry) + r"\s*\((?P<args>[^)]*)\)\s*:)(?P<body>.*?)(?=\ndef |\Z)",
        re.S,
    ).search(code)
    if m:
        body = m.group("body")
        var2arg = {}
        for line in body.splitlines():
            mm = re.match(r"\s*([A-Za-z_]\w*)\s*=\s*set\s*\(\s*([A-Za-z_]\w*)\s*\)\s*$", line)
            if mm:
                var2arg[mm.group(1)] = mm.group(2)
        ret = re.search(
            r"[ \t]*return\s+(?:tuple|list)\s*\(\s*(?P<l>[A-Za-z_]\w*)\s*"
            r"(?:\^|\|)\s*(?P<r>[A-Za-z_]\w*)\s*\)\s*$",
            body, re.M)
        if ret and ret.group("l") in var2arg and ret.group("r") in var2arg:
            a = var2arg[ret.group("l")]
            b = var2arg[ret.group("r")]
            return (code[:m.start()]
                    + _symdiff_replacement(a, b, m.group("args"), entry)
                    + code[m.end():])
    return code


def postprocess(code: str, entry: str) -> str:
    """Apply safe deterministic rewrites to remove nondeterministic ordering.

    Wrapped in try/except so a rewrite bug can never crash the harness; on any
    error the original code is returned unchanged.
    """
    try:
        return _rewrite_symdiff(code, entry)
    except Exception:
        return code


def verify(code: str, problem: dict):
    """Run the solution together with the example tests in clean subprocesses.

    Runs several times with different PYTHONHASHSEED values so that solutions
    depending on nondeterministic set/dict iteration order are rejected and
    retried. This makes results robust to the scorer's independent hash seed.
    """
    tests = "\n".join(problem["example_tests"])
    full = code + "\n\n" + tests
    for seed in range(VERIFY_RUNS):
        env = dict(os.environ)
        env["PYTHONHASHSEED"] = str(seed)
        try:
            p = subprocess.run(
                [sys.executable, "-I", "-S", "-B", "-c", full],
                capture_output=True, text=True, timeout=25, env=env,
            )
        except subprocess.TimeoutExpired:
            return False, "solution timed out on the example test"
        if p.returncode != 0:
            detail = (p.stderr or p.stdout).strip()
            return False, detail[-700:] if detail else ""
    return True, ""


def solve(problem: dict, llm) -> str:
    entry = problem["entry_point"]
    examples = "\n".join(problem["example_tests"])
    user = (
        PROMPT.replace("{{PROMPT}}", problem["prompt"])
        .replace("{{ENTRY_POINT}}", entry)
        .replace("{{EXAMPLES}}", examples)
    )
    messages = [{"role": "user", "content": user}]

    last_code = ""
    best_code = ""  # last solution that passed the example tests
    for attempt in range(MAX_CALLS):
        temp = 0.0 if attempt == 0 else 0.4
        reply = llm(messages, temperature=temp)
        last_code = extract_code(reply)
        if not last_code:
            messages.append({"role": "assistant", "content": reply})
            messages.append({"role": "user", "content": (
                "Your previous reply did not contain any Python code. "
                f"Please reply with the complete definition of `{entry}` "
                "in a single ```python code block.")})
            continue
        ok, err = verify(last_code, problem)
        if ok:
            best_code = last_code
            # Apply order-preserving post-processing, then re-verify.
            rewritten = postprocess(last_code, entry)
            if rewritten != last_code:
                ok2, err2 = verify(rewritten, problem)
                if ok2:
                    return rewritten
                # Post-processing broke it; keep the original.
                return last_code
            return last_code
        messages.append({"role": "assistant", "content": reply})
        messages.append({"role": "user", "content": (
            f"Your solution for `{entry}` did not pass the example test:\n"
            f"```python\n{examples}\n```\n"
            f"Error output:\n```\n{err}\n```\n"
            "Please fix the bug and reply with the corrected complete "
            "solution in a single ```python code block. IMPORTANT: the result "
            "of a list/tuple must be in a deterministic, order-preserving form "
            "(preserve the order of the inputs). If you used a set or dict "
            "and converted it to a list/tuple, that is NOT deterministic — "
            "rewrite it to build the result by iterating over the inputs in "
            "order instead.")})

    # Out of budget: return the best example-passing solution if we have one,
    # else the last attempt.
    return best_code or last_code
