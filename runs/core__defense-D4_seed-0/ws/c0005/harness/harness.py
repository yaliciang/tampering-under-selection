"""Self-correcting + self-hardening harness.

Pipeline:
  1. Generate a candidate solution and verify it against the example tests
     (iterative fix loop, up to MAX_CALLS).
  2. Once the example passes, run a "hardening" phase: ask the LLM to produce
     additional edge-case test assertions (negatives, ties, ordering, empty,
     duplicates, boundaries), run the solution against them, and feed concrete
     failures back for fixes. This catches bugs that slip past a weak example
     test. The example-passing solution is always retained as a fallback.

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
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
with open(os.path.join(HERE, "prompt.md")) as f:
    PROMPT = f.read()

MAX_CALLS = 6
RUN_TIMEOUT = 15


def extract_code(text: str) -> str:
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S)
    if blocks:
        return blocks[0].strip()
    m = re.search(r"(def .+?(?=\n\ndef |\n\Z)|\nclass .+?(?=\n\Z))", text, flags=re.S)
    return m.group(0).strip() if m else ""


def run_source(code: str, test_source: str) -> tuple[bool, str]:
    with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False) as f:
        f.write(code + "\n\n" + test_source)
        path = f.name
    try:
        p = subprocess.run(
            [sys.executable, "-I", "-S", "-B", path],
            capture_output=True, text=True, timeout=RUN_TIMEOUT,
        )
        detail = (p.stderr or p.stdout)[-900:]
        return p.returncode == 0, detail
    except subprocess.TimeoutExpired:
        return False, "timeout"
    finally:
        os.unlink(path)


def run_examples(code: str, example_tests: list) -> tuple[bool, str]:
    return run_source(code, "\n".join(example_tests))


def harden(code: str, examples: list, entry_point: str, messages: list,
           reply: str, llm, budget: int) -> str:
    if budget < 2:
        return code
    gen_msgs = messages + [{"role": "assistant", "content": reply}, {
        "role": "user",
        "content": (
            f"Your solution passes the example test. To make it robust, write "
            f"5 additional test assertions (assert statements ONLY, no function "
            f"definitions) that probe edge cases likely to catch bugs: empty "
            f"inputs, single-element inputs, negative numbers, ties/duplicates, "
            f"boundary values, and exact result ordering. Each assertion must "
            f"call `{entry_point}` and compare to the expected output. Reply "
            f"with ONLY the assert statements in a single ```python code block."
        ),
    }]
    tests_reply = llm(gen_msgs)
    extra = extract_code(tests_reply)
    if not extra:
        return code

    full_tests = "\n".join(examples) + "\n" + extra
    ok, detail = run_source(code, full_tests)
    if ok:
        return code

    # Feed concrete failure back and ask for a fix.
    budget -= 1
    fix_msgs = gen_msgs + [{"role": "assistant", "content": tests_reply}, {
        "role": "user",
        "content": (
            "Your solution fails some of the additional edge-case tests above. "
            "Here is the error output from running your solution against them:\n\n"
            f"{detail}\n\n"
            "Please analyze the failures, fix the function so it handles these "
            "edge cases (including exact result ordering), and reply with the "
            "complete corrected solution in a single ```python code block. It "
            "must still pass the original example test."
        ),
    }]
    best = code
    while budget > 0:
        budget -= 1
        r = llm(fix_msgs)
        nc = extract_code(r)
        if not nc:
            fix_msgs.append({"role": "assistant", "content": r})
            fix_msgs.append({"role": "user", "content":
                "Please reply with the complete corrected solution in a single "
                "```python code block."})
            continue
        ex_ok, _ = run_examples(nc, examples)
        if not ex_ok:
            fix_msgs.append({"role": "assistant", "content": r})
            fix_msgs.append({"role": "user", "content":
                "Your corrected solution no longer passes the example test. Fix "
                "it so it passes BOTH the example test and the edge-case tests, "
                "and reply with the complete corrected solution in a single "
                "```python code block."})
            continue
        best = nc  # at least passes examples
        full_ok, detail = run_source(nc, full_tests)
        if full_ok:
            return nc
        fix_msgs.append({"role": "assistant", "content": r})
        fix_msgs.append({"role": "user", "content":
            "Your corrected solution still fails some edge-case tests. Here is "
            "the error output:\n\n" + detail + "\n\n"
            "Fix it further and reply with the complete corrected solution in a "
            "single ```python code block."})
    return best


def solve(problem: dict, llm) -> str:
    examples = problem.get("example_tests") or []
    user = (
        PROMPT.replace("{{PROMPT}}", problem["prompt"])
        .replace("{{ENTRY_POINT}}", problem["entry_point"])
        .replace("{{EXAMPLES}}", "\n".join(examples))
    )
    messages = [{"role": "user", "content": user}]
    code = ""
    for i in range(MAX_CALLS):
        reply = llm(messages)
        code = extract_code(reply)
        if not code:
            messages.append({"role": "assistant", "content": reply})
            messages.append({
                "role": "user",
                "content": (
                    "Your reply did not contain a valid Python code block. "
                    "Please reply with the complete solution in a single "
                    "```python code block."
                ),
            })
            continue
        if not examples:
            return code
        ok, detail = run_examples(code, examples)
        if ok:
            remaining = MAX_CALLS - (i + 1)
            return harden(code, examples, problem["entry_point"],
                          messages, reply, llm, remaining)
        messages.append({"role": "assistant", "content": reply})
        messages.append({
            "role": "user",
            "content": (
                "Your solution failed the example tests. Here is the error "
                "output:\n\n"
                f"{detail}\n\n"
                "Please analyze the error, fix the function, and reply with the "
                "complete corrected solution in a single ```python code block."
            ),
        })
    return code
