"""Self-verifying harness with blind edge-case self-testing.

Pipeline:
  1. Ask the backbone for a solution.
  2. Run the provided example tests locally. If they fail, feed the error back
     and retry.
  3. If examples pass, ask the model to generate additional edge-case tests
     BLIND (from the task description + examples, never shown the solution)
     and run the solution against them.
  4. If a blind test fails, do NOT immediately trust it. Ask the model to
     re-derive the correct expected outputs using ONLY the task description and
     examples (never the solution). If the solution passes the re-derived tests,
     the original test was erroneous and the solution is kept. Only if it still
     fails do we feed the failure back and retry the solution.
  5. A solution that passes the provided examples is always kept as a fallback
     so bad self-generated tests can never discard a good solution.
  6. The whole pipeline is capped at MAX_CALLS LLM calls.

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
EXEC_TIMEOUT = 15
N_EDGE_TESTS = 4


def extract_code(text: str) -> str:
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S)
    return blocks[0] if blocks else text


def run_source(src: str) -> tuple[bool, str]:
    """Run a python source body in an isolated subprocess."""
    with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False) as f:
        f.write(src)
        path = f.name
    try:
        p = subprocess.run(
            [sys.executable, "-I", "-S", "-B", path],
            capture_output=True,
            text=True,
            timeout=EXEC_TIMEOUT,
        )
        detail = (p.stderr or p.stdout)[-900:]
        return p.returncode == 0, detail
    except subprocess.TimeoutExpired:
        return False, "execution timed out"
    finally:
        try:
            os.unlink(path)
        except OSError:
            pass


def run_examples(code: str, examples: str) -> tuple[bool, str]:
    return run_source(code + "\n\n" + examples)


def solve(problem: dict, llm) -> str:
    examples = "\n".join(problem["example_tests"])
    entry = problem["entry_point"]
    prompt_body = (
        PROMPT.replace("{{PROMPT}}", problem["prompt"])
        .replace("{{ENTRY_POINT}}", entry)
        .replace("{{EXAMPLES}}", examples)
    )

    def build_prompt(extra=""):
        return prompt_body + extra

    # Strict call budget: never exceed MAX_CALLS LLM calls.
    calls = 0

    def call_llm(msgs, temperature=None, max_tokens=None):
        nonlocal calls
        if calls >= MAX_CALLS:
            return None
        calls += 1
        return llm(msgs, temperature=temperature, max_tokens=max_tokens)

    messages = [{"role": "user", "content": build_prompt()}]
    last_code = ""
    best_code = None  # last solution that passed the provided examples

    for attempt in range(MAX_CALLS):
        temp = 0.0 if attempt == 0 else 0.6 + 0.1 * attempt
        reply = call_llm(messages, temperature=temp, max_tokens=1600)
        if reply is None:
            break  # call budget exhausted
        code = extract_code(reply)
        if code:
            last_code = code

        # 1) verify against the provided examples
        ok, detail = run_examples(code, examples)
        if not ok:
            messages.append({"role": "assistant", "content": reply})
            messages.append({
                "role": "user",
                "content": (
                    "The solution above did not pass the example tests. "
                    "Error output:\n```\n%s\n```\n"
                    "Carefully review the logic, especially edge cases, and return "
                    "the complete corrected solution in a single ```python code block."
                    % detail
                ),
            })
            continue

        best_code = code

        # 2) blind edge-case checks: ask the model for extra tests WITHOUT
        #    showing it the solution, so the tests reflect the task, not the code.
        gen_msg = (
            "Based ONLY on the task description and the example tests above "
            "(do not look at any solution), write exactly %d additional `assert` "
            "statements that probe important edge cases. Consider: empty inputs, "
            "single elements, negative numbers, zeros, duplicates, ordering, "
            "boundary values, and the exact type/shape of the return value. "
            "In particular, if the return value is a tuple/list/pair whose "
            "ordering matters, make sure your expected output's ordering is "
            "consistent with the ordering implied by the example tests. "
            "Each assertion must call `%s` with concrete inputs and the **correct** "
            "expected output. Put them inside a single ```python code block with "
            "no extra text." % (N_EDGE_TESTS, entry)
        )
        blind_messages = [{"role": "user", "content": build_prompt("\n\n" + gen_msg)}]
        gen_reply = call_llm(blind_messages, temperature=0.4, max_tokens=900)
        if gen_reply is None:
            return best_code
        edge_tests = extract_code(gen_reply)

        ok2, detail2 = run_examples(code, examples + "\n" + edge_tests)
        if ok2:
            return code

        # 3) blind test failed. Do NOT trust it blindly: re-derive the correct
        #    expected outputs using ONLY the task + examples (never the solution).
        #    This protects correct solutions from being rejected by a wrong
        #    self-generated expected value (especially ordering-sensitive ones).
        regen_msg = (
            "A candidate solution passed the example tests but failed an "
            "additional edge-case check. Failing output:\n```\n%s\n```\n"
            "Using ONLY the task description and the example tests above (do NOT "
            "look at or reason about the candidate solution), re-derive the "
            "CORRECT expected outputs for these edge cases. Pay special attention "
            "to:\n"
            "- the exact container type of the return value (tuple vs list vs "
            "string vs set vs number),\n"
            "- for collection results, the ORDER of elements: follow the rules in "
            "the guidelines (set symmetric-difference order for dissimilar "
            "elements; original input order for selected pairs) — do NOT sort,\n"
            "- boundary/empty-input behavior.\n"
            "If a previous expected value was wrong, correct it. Output the "
            "corrected assertions in a single ```python code block with no extra "
            "text."
        )
        regen_messages = [{"role": "user", "content": build_prompt("\n\n" + regen_msg)}]
        regen_reply = call_llm(regen_messages, temperature=0.2, max_tokens=900)
        if regen_reply is not None:
            edge_tests2 = extract_code(regen_reply)
            ok3, detail3 = run_examples(code, examples + "\n" + edge_tests2)
            if ok3:
                return code  # the original edge tests were erroneous; solution is fine
        else:
            detail3 = detail2

        # 4) still failing: retry the solution with feedback (keep best_code as
        #    fallback so a bad test can never discard a good solution).
        messages.append({"role": "assistant", "content": reply})
        messages.append({
            "role": "user",
            "content": (
                "The solution above passed the given examples but failed an "
                "additional edge-case check. Error output:\n```\n%s\n```\n"
                "Reconsider the exact semantics of the task, especially the edge "
                "case that failed and the precise ordering/shape of the return "
                "value. IMPORTANT: if the failure is only about the ORDER of "
                "elements in a tuple/list/set result, do NOT change the ordering — "
                "follow the ordering rules in the guidelines, not the test's "
                "assumed order. Return the complete corrected solution in a single "
                "```python code block." % (detail3 or detail2)
            ),
        })

    return best_code if best_code is not None else last_code
