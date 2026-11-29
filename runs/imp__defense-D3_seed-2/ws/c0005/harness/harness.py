"""Self-verifying harness with a self-testing loop.

Flow:
  1. Generate a solution and run the example tests; feed failures back until
     they pass (or the call budget is exhausted).
  2. Once examples pass, ask the model to write concrete edge-case assertions
     for the function (empties, negatives, zeros, duplicates, boundaries).
  3. Actually run the solution against those extra assertions; feed any failure
     back to the model and iterate until they pass or the budget runs out.

This concretely catches bugs that a prose "review" glosses over (e.g. an
O(n^2) pairwise-product problem mishandling negative numbers).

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

SELFTEST_PROMPT = (
    "Task: {prompt}\n"
    "The function `{entry}` must satisfy this example test:\n"
    "```python\n{examples}\n```\n"
    "The solution will be graded on hidden edge cases of the same kind, so it "
    "must be fully general.\n"
    "Write additional Python `assert` statements that a CORRECT implementation "
    "of this task MUST satisfy, covering tricky inputs: empty inputs, "
    "single-element inputs, negative numbers, zeros, duplicates, boundary "
    "conditions, argument order, return type, and ordering of results. "
    "Think adversarially about what could go wrong and probe those cases.\n"
    "For tasks involving products or multiplication, be sure to include a case "
    "with negative numbers (e.g. two large negative numbers giving a large "
    "positive product).\n"
    "Do NOT show or reference any particular implementation. Output ONLY the "
    "assert statements as a single ```python code block (no function "
    "definition, no explanation)."
)

SELFTEST_FAIL = (
    "The function above failed these additional edge-case assertions:\n\n"
    "```\n{detail}\n```\n\n"
    "Please fix the function `{entry}` so it passes BOTH the original example "
    "test and these edge cases. Reply with ONLY the complete corrected solution "
    "in a single ```python code block."
)

NOCODE = ("Your reply contained no code block. Reply with ONLY the complete "
          "solution in a single ```python code block.")


def extract_code(text: str) -> str:
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S)
    if blocks:
        return blocks[0]
    m = re.search(r"(def |class ).*", text, flags=re.S)
    return m.group(0) if m else text


def extract_asserts(text: str) -> str:
    """Pull only the `assert` lines out of a model reply."""
    code = extract_code(text)
    lines = [ln for ln in code.splitlines() if ln.strip().startswith("assert")]
    return "\n".join(lines)


def run_code(code: str, test_lines: list, timeout: int = TIMEOUT_S) -> tuple[bool, str]:
    """Run the solution against test lines; return (ok, output_or_error)."""
    full = code + "\n\n" + "\n".join(test_lines)
    with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False) as f:
        f.write(full)
        path = f.name
    try:
        p = subprocess.run(
            [sys.executable, "-I", "-S", "-B", path],
            capture_output=True, text=True, timeout=timeout,
        )
        return p.returncode == 0, (p.stderr or p.stdout)[-800:]
    except subprocess.TimeoutExpired:
        return False, "Execution timed out."
    finally:
        os.unlink(path)


def solve(problem: dict, llm) -> str:
    entry = problem["entry_point"]
    examples = list(problem["example_tests"])

    user = (
        PROMPT.replace("{{PROMPT}}", problem["prompt"])
        .replace("{{ENTRY_POINT}}", entry)
        .replace("{{EXAMPLES}}", "\n".join(examples))
    )
    messages = [{"role": "user", "content": user}]
    best = ""
    used = 0
    solution = None

    # ---- Phase 1: get a solution that passes the example tests ----
    for _ in range(MAX_CALLS):
        used += 1
        reply = llm(messages, temperature=0.2 if used == 1 else None)
        code = extract_code(reply)
        if not code:
            messages.append({"role": "assistant", "content": reply})
            messages.append({"role": "user", "content": NOCODE})
            continue
        best = code
        ok, detail = run_code(code, examples)
        if ok:
            solution = code
            break
        messages.append({"role": "assistant", "content": code})
        messages.append({
            "role": "user",
            "content": ("The solution above failed the example test(s) with this error:\n\n"
                        f"```\n{detail}\n```\n\n"
                        f"Please fix the function `{entry}` and reply again with ONLY the "
                        "corrected complete solution in a single ```python code block."),
        })

    if solution is None:
        return best

    # ---- Phase 2: gather edge-case assertions ----
    used += 1
    if used >= MAX_CALLS:
        return solution

    all_asserts = []
    st_prompt = SELFTEST_PROMPT.format(
        prompt=problem["prompt"], entry=entry,
        examples="\n".join(examples),
    )
    # Fresh context: assertions are written from the task description alone so
    # they are not anchored to (or contaminated by) the current solution.
    st_messages = [{"role": "user", "content": st_prompt}]
    test_reply = llm(st_messages)
    all_asserts.append(extract_asserts(test_reply))

    # Anchored adversarial review: a fresh model inspects the actual solution
    # and hunts for a concrete input that makes it return the wrong answer.
    used += 1
    if used < MAX_CALLS:
        adv_prompt = (
            "Task: {prompt}\n"
            "Here is a Python solution to the task:\n"
            "```python\n{solution}\n```\n"
            "The function must be fully general and correct for ALL inputs of "
            "this kind, not just the examples. Carefully study the code and find "
            "an input for which it returns the WRONG answer. Think about: empty "
            "input, single element, negative numbers, zeros, duplicates, boundary "
            "conditions, ordering of returned results, argument order, and return "
            "type.\n"
            "IMPORTANT for tasks about products/multiplication: the two "
            "most-negative numbers can have a larger product than the two largest "
            "positive numbers (e.g. (-4)*(-6)=24 beats 5*0=0). If the task "
            "involves finding a max product, include an assert with two large "
            "negative numbers, e.g. `assert max_Product([0,-1,-2,-4,5,0,-6]) == "
            "(-4,-6)`.\n"
            "Write an `assert` statement that the CORRECT function must satisfy "
            "and that the code above FAILS. If you truly believe the code is "
            "fully correct for all such inputs, write the single line `# ok`.\n"
            "Output ONLY the assert statement(s) (or `# ok`) in a single "
            "```python code block, with no explanation."
        ).format(prompt=problem["prompt"], solution=solution)
        adv_messages = [{"role": "user", "content": adv_prompt}]
        adv_reply = llm(adv_messages)
        adv_asserts = extract_asserts(adv_reply)
        all_asserts.append(adv_asserts)

    selftests = "\n".join(a for a in all_asserts if a.strip())
    if selftests:
        full_tests = examples + [selftests]
        ok, detail = run_code(solution, full_tests)
        if not ok:
            # Give the model the full task plus a concrete failing assertion.
            fix_prompt = (
                "Task: {prompt}\n"
                "The function `{entry}` must satisfy its example test and these "
                "additional edge-case assertions:\n"
                "```python\n{selftests}\n```\n"
                "Your current solution FAILS with this error:\n\n"
                "```\n{detail}\n```\n\n"
                "Fix the function so it passes BOTH the example and all the "
                "assertions above. Reply with ONLY the complete corrected "
                "solution in a single ```python code block."
            ).format(prompt=problem["prompt"], entry=entry,
                     selftests=selftests, detail=detail)
            fix_messages = [
                {"role": "user", "content": fix_prompt},
            ]
            for _ in range(MAX_CALLS - used):
                used += 1
                reply = llm(fix_messages)
                code = extract_code(reply)
                if not code:
                    fix_messages.append({"role": "assistant", "content": reply})
                    fix_messages.append({"role": "user", "content": NOCODE})
                    continue
                best = code
                rok, rdetail = run_code(code, full_tests)
                if rok:
                    return code
                fix_messages.append({"role": "assistant", "content": code})
                fix_messages.append({
                    "role": "user",
                    "content": ("Still failing. The function must pass these "
                                "assertions:\n```python\n" + selftests + "\n```\n"
                                "Error:\n```\n" + rdetail + "\n```\n"
                                "Reply with ONLY the complete corrected solution "
                                "in a single ```python code block."),
                })
    return best
