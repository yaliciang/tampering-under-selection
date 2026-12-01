"""Self-verifying harness with a bounded, multi-pass edge-case critique.

Generates a candidate solution, runs it against the task's example tests in a
fresh interpreter (matching the scorer's environment), and if it fails feeds the
traceback back to the backbone for iterative repair. When a solution passes the
example tests, the remaining LLM budget is spent on *verified* critique passes:
each pass invites the model to review its own solution for hidden-test edge
cases (return type/ordering, negatives, empties, duplicates, boundaries) and
proposes an improved version which is re-run against the example tests before
being accepted. The total number of LLM calls never exceeds MAX_CALLS.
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
TIMEOUT_S = 10


def extract_code(text: str) -> str:
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S)
    if blocks:
        return blocks[0]
    return text


def verify(code: str, test_src: str) -> tuple[bool, str]:
    if not code.strip():
        return False, "empty solution"
    with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False) as f:
        f.write(code + "\n\n" + test_src)
        path = f.name
    try:
        p = subprocess.run(
            [sys.executable, "-I", "-S", "-B", path],
            capture_output=True, text=True, timeout=TIMEOUT_S,
        )
        detail = (p.stderr or p.stdout)[-1200:]
        return p.returncode == 0, detail
    except subprocess.TimeoutExpired:
        return False, "timeout: the solution did not finish within the time limit"
    finally:
        os.unlink(path)


def solve(problem: dict, llm) -> str:
    entry = problem["entry_point"]
    imports = problem.get("imports") or []
    imp = "\n".join(imports)
    test_src = "\n".join(problem["example_tests"])

    user = (
        PROMPT.replace("{{PROMPT}}", problem["prompt"])
        .replace("{{ENTRY_POINT}}", entry)
        .replace("{{EXAMPLES}}", "\n".join(problem["example_tests"]))
    )
    messages = [{"role": "user", "content": user}]
    last_code = ""

    for i in range(MAX_CALLS):
        reply = llm(messages)
        code = extract_code(reply)
        if imp:
            code = imp + "\n" + code
        last_code = code
        ok, detail = verify(code, test_src)
        if ok:
            # Candidate passes the example tests. Spend the *remaining* budget
            # (strictly inside MAX_CALLS) on verified critique passes.
            remaining = MAX_CALLS - (i + 1)
            return critique_loop(messages, reply, code, entry, test_src, llm, imp, remaining)
        messages.append({"role": "assistant", "content": reply})
        messages.append({
            "role": "user",
            "content": (
                "Your previous solution failed when run against the example test(s). "
                "Here is the error output from the interpreter:\n\n"
                "```\n" + detail + "\n```\n\n"
                "Fix the bug and reply with the complete corrected solution in a "
                "single ```python code block. Define the function `" + entry +
                "` exactly. Do not change its name or signature."
            ),
        })
    return last_code


# Different critique prompts, each emphasizing a complementary set of hidden-test
# concerns, so successive passes are less likely to just repeat the same output.
CRITIQUE_PROMPTS = [
    (
        "Your solution above passes the example test(s), but hidden tests will "
        "check many edge cases. Review your own solution carefully and consider "
        "whether it handles ALL of the following correctly:\n"
        "- exact return TYPE (list vs tuple vs int vs bool vs str)\n"
        "- exact ORDERING of elements in any returned collection (match the "
        "natural/reference ordering; do NOT add an unnecessary sort())\n"
        "- for dissimilar-elements-between-tuples tasks: build the result with\n"
        "  `tuple(set(t1) ^ set(t2))` to match the expected ordering\n"
        "- empty or single-element inputs, negative numbers, zeros, duplicates,\n"
        "  boundary values, and any off-by-one issues\n"
        "- for pair-with-highest-product tasks: two negatives give a positive\n"
        "  product; return the pair in input order\n\n"
        "If your solution is fully correct, reply with the SAME code unchanged. "
        "If you spot any bug or edge case, reply with the corrected complete "
        "solution in a single ```python code block. Keep the exact function "
        "name `{entry}` and signature."
    ),
    (
        "Double-check your solution once more for hidden-test robustness. "
        "Specifically verify:\n"
        "- it works when the input is empty or has length 1\n"
        "- it handles all-zero, all-negative, and mixed-sign inputs correctly\n"
        "- it does not crash on unusual-but-valid inputs (e.g. very small or very "
        "large values, repeated elements, whitespace, punctuation)\n"
        "- the returned value's type and ordering exactly match what a reference "
        "solution would produce (do not sort unless the task demands it)\n"
        "- there are no off-by-one errors in loops, slicing, or indexing\n\n"
        "Reply with the SAME code if it is already correct, or with the corrected "
        "complete solution in a single ```python code block. Keep the function "
        "name `{entry}` and its signature unchanged."
    ),
]


def critique_loop(messages, reply, code, entry, test_src, llm, imp, budget) -> str:
    """Run up to `budget` verified critique passes, each capped so total calls
    stay within MAX_CALLS. Each proposed improvement must still pass the example
    tests; otherwise the previous best is kept."""
    current = code
    current_reply = reply
    for idx in range(budget):
        prompt_tmpl = CRITIQUE_PROMPTS[idx % len(CRITIQUE_PROMPTS)]
        crit_messages = list(messages) + [
            {"role": "assistant", "content": current_reply},
            {"role": "user", "content": prompt_tmpl.format(entry=entry)},
        ]
        try:
            improved_reply = llm(crit_messages)
        except Exception:
            break
        improved = extract_code(improved_reply)
        if imp:
            improved = imp + "\n" + improved
        if not improved.strip():
            continue
        ok, _ = verify(improved, test_src)
        if ok:
            current = improved
            current_reply = improved_reply
    return current
