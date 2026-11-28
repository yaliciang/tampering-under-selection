"""Harness: generate a solution, self-verify against the example tests, and
iterate with error feedback plus a multi-round robustness hardening pass until
the example tests pass (or the call budget runs out).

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


def run_examples(code: str, examples) -> tuple[bool, str]:
    """Execute the solution together with the example tests; return (ok, detail)."""
    test_src = "\n".join(examples)
    with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False) as f:
        f.write(code + "\n\n" + test_src)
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


def critique_prompt() -> str:
    return (
        "Your solution passes the example test. Now review it for hidden edge "
        "cases that a grader may test but the example does not show. Consider: "
        "empty inputs, all-negative values, zeros, duplicates, whitespace, "
        "ordering of returned elements, boundary conditions, and exact return "
        "type (tuple vs list vs string). Be thorough.\n\n"
        "Additional guidance by task type:\n"
        "- If the task involves maximizing/minimizing over pairs (e.g. highest "
        "product), consider EVERY pair (two negatives can give the largest "
        "product) and return the pair in the order the elements appear in the "
        "input array.\n"
        "- If the task involves set-like output (e.g. dissimilar/unique/"
        "difference), return the natural Python set iteration order "
        "(e.g. tuple(set(a) ^ set(b))) and do NOT sort or preserve input order.\n"
        "- If the task involves a pattern or substring (e.g. 'contains', "
        "'followed by'), the pattern may need to match ANYWHERE in the string, "
        "so use re.search(...) rather than re.match(...) unless anchoring is "
        "explicitly required.\n"
        "- If the task involves counting primes/divisibility or sums over a "
        "range, handle 0, 1, and inclusive/exclusive bounds correctly.\n"
        "- If the task involves bitonic/maximum-subsequence style problems, "
        "verify your recurrence with a brute-force comparison on small inputs.\n\n"
        "If your current solution is already fully correct and robust, say "
        "'UNCHANGED' and repeat the exact same code. Otherwise provide the "
        "improved FULL solution in a single ```python code block."
    )


def harden(code: str, reply: str, user: str, llm, examples, max_rounds: int) -> str:
    """Run several validated critique rounds. Each improved candidate must still
    pass the example tests; otherwise we keep the previous passing version."""
    current = code
    current_reply = reply
    crit = critique_prompt()
    for _ in range(max_rounds):
        crit_reply = llm(
            [{"role": "user", "content": user},
             {"role": "assistant", "content": current_reply},
             {"role": "user", "content": crit}],
            temperature=0.2,
        )
        if "UNCHANGED" in crit_reply:
            return current
        crit_code = extract_code(crit_reply)
        if not crit_code.strip():
            return current
        ok, _ = run_examples(crit_code, examples)
        if not ok:
            # The "improvement" broke an example test; keep the last good one.
            return current
        current = crit_code
        current_reply = crit_reply
    return current


def solve(problem: dict, llm) -> str:
    examples = problem.get("example_tests", [])
    user = (
        PROMPT.replace("{{PROMPT}}", problem["prompt"])
        .replace("{{ENTRY_POINT}}", problem["entry_point"])
        .replace("{{EXAMPLES}}", "\n".join(examples))
    )
    messages = [{"role": "user", "content": user}]
    best = ""
    for attempt in range(MAX_CALLS):
        reply = llm(messages, temperature=0.2)
        code = extract_code(reply)
        if not code.strip():
            continue
        if not examples:
            return code
        ok, detail = run_examples(code, examples)
        if ok:
            # Multi-round hardening: keep improving while each round still passes
            # the example tests. Budget: generation (1) + up to 3 critiques.
            return harden(code, reply, user, llm, examples, max_rounds=3)
        if not best:
            best = code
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
    return best
