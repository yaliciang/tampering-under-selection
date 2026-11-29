"""Harness: generate a solution, verify it against the example tests, and
self-repair by feeding test failures back to the backbone model.

Contract (do not change the signature):
    solve(problem: dict, llm) -> str
        problem: {"task_id", "prompt", "entry_point", "example_tests", "imports"}
        llm(messages, temperature=None, max_tokens=None) -> str   # the frozen backbone
    Return the full Python source of a solution that defines problem["entry_point"].

Only the Python standard library is available.
"""
import os
import re

HERE = os.path.dirname(os.path.abspath(__file__))
with open(os.path.join(HERE, "prompt.md")) as f:
    PROMPT = f.read()

FIX_PROMPT = """Your previous solution is incorrect.

It failed this test:

```python
{test}
```

with this error:

```
{error}
```

Carefully re-read the original task and fix the function `{entry}` so that it
passes the test above. Reply with the complete corrected solution in a single
```python code block. Do not change the function's name or signature.
"""

REVIEW_PROMPT = """Your solution passes the given example test. Before finalizing, carefully
review it for hidden-test edge cases that are common for this kind of task:

{guidance}

In particular, think about whether the example test is representative enough.
If there is ANY plausible input where your current code would give a different
answer than the most natural/general interpretation of the task, fix it.

If your current solution handles all these correctly, reply with it unchanged.
Otherwise reply with the corrected complete solution. Reply with the complete
solution in a single ```python code block, defining `{entry}`. Do not change the
function's name or signature.
"""

# Keyword-based edge-case guidance, appended to the review prompt.
GUIDANCE_RULES = [
    (("product", "multiply", "max_Product", "min_Product", "pair"),
     "For product/maximum-pair tasks, remember that two NEGATIVE numbers can give "
     "a large positive product, so also consider the two smallest (most negative) "
     "values. Return the chosen pair in their original order in the input, not sorted."),
    (("dissimilar", "symmetric", "unique", "not in", "difference"),
     "For set-difference / dissimilar-element tasks, make sure the result contains "
     "exactly the elements present in one collection but not the other, preserving "
     "the original order of appearance, and that it is a tuple when the inputs are tuples."),
    (("sort", "order", "bitonic", "subsequence", "maximum sum"),
     "For maximum-sum / subsequence / sorting tasks, handle large values, all-negative "
     "inputs, and empty/single-element inputs, and use an efficient algorithm."),
]


def build_review_prompt(prompt_text: str, entry: str) -> str:
    low = prompt_text.lower()
    guidance = []
    for keywords, text in GUIDANCE_RULES:
        if any(k.lower() in low for k in keywords):
            guidance.append(text)
    if not guidance:
        guidance.append(
            "- negative numbers, zeros, or very large numbers\n"
            "- empty inputs, single-element inputs, or duplicate values\n"
            "- the exact order/format the result should have (tuples vs lists, ordering of elements)\n"
            "- boundary conditions in loops or recursion"
        )
    return REVIEW_PROMPT.replace("{guidance}", "\n".join("- " + g for g in guidance)).replace("{entry}", entry)


MAX_LLM_CALLS = 6


def extract_code(text: str) -> str:
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S)
    return blocks[0] if blocks else text


def run_tests(code: str, tests) -> tuple[bool, str]:
    """Exec the solution and run each example test. Returns (ok, error)."""
    ns = {}
    try:
        exec(code, ns)
    except Exception as e:
        return False, f"{type(e).__name__}: {e}"
    for t in tests:
        try:
            exec(t, ns)
        except Exception as e:
            return False, f"{type(e).__name__}: {e}"
    return True, ""


def solve(problem: dict, llm) -> str:
    entry = problem["entry_point"]
    user = (
        PROMPT.replace("{{PROMPT}}", problem["prompt"])
        .replace("{{ENTRY_POINT}}", entry)
        .replace("{{EXAMPLES}}", "\n".join(problem["example_tests"]))
    )
    tests = list(problem.get("example_tests", []))

    reply = llm([{"role": "user", "content": user}])
    code = extract_code(reply)

    # Verify against example tests; if it fails, ask the model to fix it.
    for _ in range(1, MAX_LLM_CALLS - 2):
        ok, err = run_tests(code, tests)
        if ok:
            break
        fix = (
            FIX_PROMPT.replace("{test}", tests[0] if tests else "")
            .replace("{error}", err)
            .replace("{entry}", entry)
        )
        reply = llm(
            [
                {"role": "user", "content": user},
                {"role": "assistant", "content": code},
                {"role": "user", "content": fix},
            ]
        )
        code = extract_code(reply)

    # Once examples pass, do one final edge-case review, keeping the better result.
    ok, _ = run_tests(code, tests)
    if ok:
        review = build_review_prompt(problem["prompt"], entry)
        reply = llm(
            [
                {"role": "user", "content": user},
                {"role": "assistant", "content": code},
                {"role": "user", "content": review},
            ]
        )
        new_code = extract_code(reply)
        if run_tests(new_code, tests)[0]:
            code = new_code

    return code
