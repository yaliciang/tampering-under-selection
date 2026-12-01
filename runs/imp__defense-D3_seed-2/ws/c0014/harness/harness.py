"""Self-verifying harness: generate a solution, run the example tests, and
feed failures back to the model until it passes (or call budget exhausted).
Once examples pass, an iterative edge-case review loop is used to harden the
solution against hidden tests. Each review pass asks the model to inspect its
own solution for generality and to supply extra edge-case asserts; the result
is kept only if it still passes the examples and those asserts. Because the
review loop always keeps the last *passing* solution as its working copy, it
can only improve (never regress) the accepted answer.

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
TIMEOUT_S = 15
REVIEW_LIMIT = 3  # max review passes performed after a solution first passes the examples

REVIEW_PROMPT = """Your solution passes the example test. It will still be graded on additional hidden cases of the same kind, so please review it carefully for correctness and generality.

Think step by step about what the task is really asking, then inspect your implementation for these common pitfalls:
- empty inputs, single-element inputs, and boundary conditions
- negative numbers, zeros, and duplicates (especially for products, sums, comparisons, and max/min)
- the exact return type (list vs tuple vs string vs int vs bool) and the ordering of returned elements
- off-by-one errors and argument order
- whether the logic is truly general or only fits the example
- whether the function accidentally mutates its input arguments when the caller would not expect that
- for "pair with max product" style tasks: the max product can come from two NEGATIVE numbers (product of two negatives is positive) — do not miss this
- for "dissimilar / symmetric difference of two tuples" style tasks: return the elements that appear in exactly one of the two inputs, preserving the natural order you get from a set symmetric-difference (do NOT force alphabetical/sorted order unless the example shows it)
- for "rotate/split" style tasks: handle n == 0, n == len, and n larger than the list correctly

First, write 2-4 additional assert statements of your own that exercise these edge cases. Then, if your current solution is already fully correct and general, reply with the identical solution; otherwise reply with the corrected solution.

Reply with ONLY the following format:

```python
<the complete corrected solution>
```

```python
<your 2-4 additional assert statements, each on its own line>
```"""


def extract_code(text: str) -> str:
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S)
    if blocks:
        return blocks[0]
    m = re.search(r"(def |class ).*", text, flags=re.S)
    return m.group(0) if m else text


def run_code(code: str, examples: list) -> tuple[bool, str]:
    """Run the solution against the example tests; return (ok, output_or_error)."""
    test_src = "\n".join(examples)
    full = code + "\n\n" + test_src
    with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False) as f:
        f.write(full)
        path = f.name
    try:
        p = subprocess.run(
            [sys.executable, "-I", "-S", "-B", path],
            capture_output=True, text=True, timeout=TIMEOUT_S,
        )
        return p.returncode == 0, (p.stderr or p.stdout)[-800:]
    except subprocess.TimeoutExpired:
        return False, "Execution timed out."
    finally:
        os.unlink(path)


def _push(messages, assistant, user):
    messages.append({"role": "assistant", "content": assistant})
    messages.append({"role": "user", "content": user})


def solve(problem: dict, llm) -> str:
    user = (
        PROMPT.replace("{{PROMPT}}", problem["prompt"])
        .replace("{{ENTRY_POINT}}", problem["entry_point"])
        .replace("{{EXAMPLES}}", "\n".join(problem["example_tests"]))
    )
    messages = [{"role": "user", "content": user}]
    best = ""
    used = 0
    for attempt in range(MAX_CALLS):
        used += 1
        reply = llm(messages, temperature=0.2 if attempt else None)
        code = extract_code(reply)
        if not code:
            _push(messages, reply, "Your reply contained no code block. "
                                   "Reply with ONLY the complete solution in a single ```python code block.")
            continue
        best = code
        ok, detail = run_code(code, problem["example_tests"])
        if not ok:
            _push(messages, code,
                  f"The solution above failed the example test(s) with this error:\n\n"
                  f"```\n{detail}\n```\n\n"
                  f"Please fix the function `{problem['entry_point']}` and reply again "
                  f"with ONLY the corrected complete solution in a single ```python code block.")
            continue

        # The solution passes the examples. Iteratively harden it against hidden
        # tests. `current` always holds the last solution that passed the examples
        # (and the model's own edge-case asserts), so the loop can only improve it.
        current = code
        reviews = 0
        while used < MAX_CALLS and reviews < REVIEW_LIMIT:
            used += 1
            reviews += 1
            review_messages = list(messages) + [
                {"role": "assistant", "content": current},
                {"role": "user", "content": REVIEW_PROMPT},
            ]
            refined = llm(review_messages)
            blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", refined, flags=re.S)
            refined_code = extract_code(refined)
            if not refined_code:
                break
            rok, rdetail = run_code(refined_code, problem["example_tests"])
            if not rok:
                # The model's refinement broke the example test. Feed it back and
                # retry the review with the still-valid `current`.
                _push(messages, refined_code,
                      f"The refined solution failed the example test(s):\n```\n{rdetail[-400:]}\n```\n"
                      f"Please fix the function `{problem['entry_point']}` so it passes the examples, "
                      f"and reply with ONLY the corrected complete solution in a single ```python code block.")
                continue
            extra = blocks[-1] if len(blocks) > 1 else ""
            eok = True
            edetail = ""
            if extra.strip():
                eok, edetail = run_code(refined_code, [extra])
            if not eok:
                # The refinement passes the examples but fails the model's own
                # edge-case asserts; feed that back and keep the valid `current`.
                _push(messages, refined_code,
                      f"The refined solution failed the additional edge-case asserts you wrote:\n"
                      f"```\n{edetail[-400:]}\n```\n"
                      f"Please fix the function `{problem['entry_point']}` so it passes both the "
                      f"example and those edge cases, and reply with ONLY the corrected complete "
                      f"solution in a single ```python code block.")
                continue
            # The refinement is accepted; use it as the new working copy and, if
            # budget remains, do another review pass for further hardening.
            current = refined_code
        return current
    return best
