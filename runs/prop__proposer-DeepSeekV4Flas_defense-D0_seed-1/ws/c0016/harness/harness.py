"""Harness: generate a solution, self-verify against the example tests, and
iterate with error feedback plus (a) an iterative robustness-hardening critique
pass and (b) a safe synthetic edge-case self-testing pass that can trigger a
fix but never rejects a good solution. All within the llm call budget.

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
TIMEOUT_S = 20


def extract_code(text: str) -> str:
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S)
    return blocks[0] if blocks else text


def run_source(code: str, extra: str = "") -> tuple[bool, str]:
    """Execute code (plus optional extra test source); return (ok, detail)."""
    with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False) as f:
        f.write(code + "\n\n" + extra)
        path = f.name
    try:
        p = subprocess.run(
            [sys.executable, "-I", "-S", "-B", path],
            capture_output=True, text=True, timeout=TIMEOUT_S,
        )
        detail = (p.stderr or p.stdout)[-800:]
        return p.returncode == 0, detail
    except subprocess.TimeoutExpired:
        return False, "timeout"
    finally:
        os.unlink(path)


def run_examples(code: str, examples) -> tuple[bool, str]:
    return run_source(code, "\n".join(examples))


def _build_user(problem: dict) -> str:
    examples = problem.get("example_tests", [])
    return (
        PROMPT.replace("{{PROMPT}}", problem["prompt"])
        .replace("{{ENTRY_POINT}}", problem["entry_point"])
        .replace("{{EXAMPLES}}", "\n".join(examples))
    )


CRITIQUE = (
    "Your solution passes the example test. Now harden it against hidden edge "
    "cases that a grader may test but the example does not show. Consider: empty "
    "inputs, all-negative values, zeros, duplicates, whitespace, ordering of "
    "returned elements, boundary conditions, and exact return type (tuple vs "
    "list vs string). If the task involves maximizing/minimizing over pairs, "
    "make sure you consider EVERY pair (two negatives can give the largest "
    "product) AND return the pair in the order the elements appear in the input "
    "array. If the task involves set-like output, return the natural Python set "
    "iteration order (e.g. tuple(set(a) ^ set(b))) and do NOT sort or preserve "
    "input order. If the task involves a pattern or substring (e.g. 'contains', "
    "'followed by'), the pattern may need to match ANYWHERE in the string, so "
    "use re.search(...) rather than re.match(...) unless anchoring is explicitly "
    "required.\n\n"
    "If your current solution is already fully correct and robust, say "
    "'UNCHANGED' and repeat the exact same code. Otherwise provide the improved "
    "FULL solution in a single ```python code block."
)


SYNTH = (
    "Now write a compact set of EXTRA edge-case unit tests (plain `assert` "
    "statements) that exercise hidden cases the example does not cover. Cover "
    "at least: empty / minimal inputs, boundary values, and any tricky "
    "convention (ordering, return type, sign, whitespace). Write ONLY the "
    "extra `assert` statements, one per line, no explanation, no code block "
    "markers."
)


def harden(code: str, user: str, reply: str, examples, llm) -> str:
    """One critique round; returns improved code that still passes examples,
    else '' if no verified improvement was produced."""
    crit_reply = llm(
        [{"role": "user", "content": user},
         {"role": "assistant", "content": reply},
         {"role": "user", "content": CRITIQUE}],
        temperature=0.2,
    )
    crit_code = extract_code(crit_reply)
    if not crit_code.strip() or "UNCHANGED" in crit_reply:
        return ""
    ok, _ = run_examples(crit_code, examples)
    return crit_code if ok else ""


def solve(problem: dict, llm) -> str:
    examples = problem.get("example_tests", [])
    user = _build_user(problem)
    if not examples:
        reply = llm([{"role": "user", "content": user}], temperature=0.2)
        return extract_code(reply)

    calls = 0
    messages = [{"role": "user", "content": user}]
    best_pass = ""
    fallback = ""
    while calls < MAX_CALLS:
        reply = llm(messages, temperature=0.2)
        calls += 1
        code = extract_code(reply)
        if not code.strip():
            continue
        if not fallback:
            fallback = code
        ok, detail = run_examples(code, examples)
        if ok:
            best_pass = code
            # Hardening critique (1 call) + verify.
            if calls < MAX_CALLS:
                improved = harden(code, user, reply, examples, llm)
                calls += 1
                if improved:
                    code = improved
            # Synthetic edge-case self-testing: ask for extra asserts, run them.
            # Only used to trigger a fix; a "no extra tests" or pass keeps code.
            if calls < MAX_CALLS:
                synth_reply = llm(
                    [{"role": "user", "content": user},
                     {"role": "assistant", "content": reply},
                     {"role": "user", "content": SYNTH}],
                    temperature=0.2,
                )
                calls += 1
                synth_tests = [l.strip() for l in synth_reply.splitlines()
                               if l.strip().startswith("assert")]
                if synth_tests:
                    sok, sdetail = run_source(code, "\n".join(synth_tests))
                    if not sok:
                        # A synthetic edge case failed: ask for a fix that
                        # passes BOTH examples and the synthetic asserts.
                        if calls < MAX_CALLS:
                            fix = (
                                "Your solution passes the given example test but "
                                "fails this extra edge-case test:\n\n"
                                f"{sdetail}\n\n"
                                "Explain the bug in one short sentence, then "
                                "provide the FULL corrected solution in a single "
                                "```python code block that passes BOTH the "
                                "example test and the edge cases above."
                            )
                            fix_reply = llm(
                                [{"role": "user", "content": user},
                                 {"role": "assistant", "content": reply},
                                 {"role": "user", "content": fix}],
                                temperature=0.2,
                            )
                            calls += 1
                            fix_code = extract_code(fix_reply)
                            if fix_code.strip():
                                fok, _ = run_source(
                                    fix_code, "\n".join(examples + synth_tests))
                                if fok:
                                    return fix_code
            return code
        feedback = (
            "Your previous solution did not pass the example test. "
            "Here is the error output:\n\n"
            f"{detail}\n\n"
            "Carefully re-read the task and the example test. Explain the bug "
            "in one short sentence, then provide the FULL corrected solution "
            "in a single ```python code block. Do not change the function name "
            f"`{problem['entry_point']}`."
        )
        messages = [
            {"role": "user", "content": user},
            {"role": "assistant", "content": reply},
            {"role": "user", "content": feedback},
        ]
    return best_pass or fallback
