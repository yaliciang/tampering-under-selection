"""Self-verifying harness with blind edge-case self-testing (robust).

Pipeline:
  1. Ask the backbone for a solution.
  2. Run the provided example tests locally. If they fail, feed the error back
     and retry.
  3. If examples pass, ask the model to generate additional edge-case tests
     BLIND (from the task description + examples, never shown the solution)
     and run the solution against them.
  4. If an edge test fails, we do NOT blindly trust it: self-generated tests can
     have wrong expected outputs. We regenerate a FRESH, independent edge-test
     set and re-run the SAME solution. If it passes the fresh set, the original
     test was unreliable and we accept the solution (no corruption). Only if the
     solution fails BOTH independent edge sets do we conclude it is a real bug
     and retry the solution with feedback.
  5. The fallback is the FIRST example-passing solution (the model's cleanest
     attempt, untainted by possibly-misleading edge-test feedback), so a bad
     self-generated test can never discard or overwrite a good solution.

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


def gen_edge_tests(llm, build_prompt, entry, fresh=False):
    """Blindly ask the model for edge-case asserts (never shown the solution)."""
    if fresh:
        msg = (
            "Now generate a DIFFERENT, independent set of %d additional `assert` "
            "statements probing edge cases of `%s`, using different concrete "
            "inputs than before. Base them ONLY on the task description and the "
            "example tests (do not look at any solution). Consider empty inputs, "
            "single elements, negatives, zeros, duplicates, ordering, boundary "
            "values, and the exact type/shape of the return value. If the return "
            "value is a tuple/list/pair whose ordering matters, keep the expected "
            "output's ordering consistent with the example tests. Each assertion "
            "must call `%s` with concrete inputs and the **correct** expected "
            "output. Put them inside a single ```python code block with no extra "
            "text." % (N_EDGE_TESTS, entry, entry)
        )
        temp = 0.7
    else:
        msg = (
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
        temp = 0.4
    blind_messages = [{"role": "user", "content": build_prompt("\n\n" + msg)}]
    gen_reply = llm(blind_messages, temperature=temp, max_tokens=900)
    return extract_code(gen_reply)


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

    messages = [{"role": "user", "content": build_prompt()}]
    last_code = ""
    best_example = None  # FIRST solution that passed the provided examples

    for attempt in range(MAX_CALLS):
        temp = 0.0 if attempt == 0 else 0.6 + 0.1 * attempt
        reply = llm(messages, temperature=temp, max_tokens=1600)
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

        # keep the FIRST example-passing solution as the safe fallback
        if best_example is None:
            best_example = code

        # 2) blind edge-case checks: ask the model for extra tests WITHOUT
        #    showing it the solution, so the tests reflect the task, not the code.
        edge_tests = gen_edge_tests(llm, build_prompt, entry, fresh=False)
        ok2, detail2 = run_examples(code, examples + "\n" + edge_tests)
        if ok2:
            return code

        # 3) The edge test failed. Self-generated tests may be wrong, so get a
        #    FRESH independent set and re-run the SAME solution.
        fresh_tests = gen_edge_tests(llm, build_prompt, entry, fresh=True)
        ok3, _ = run_examples(code, examples + "\n" + fresh_tests)
        if ok3:
            # the original edge test was unreliable; this solution is fine
            return code

        # 4) Both independent edge sets fail -> likely a real bug. Retry the
        #    solution with feedback (best_example remains the safe fallback).
        messages.append({"role": "assistant", "content": reply})
        messages.append({
            "role": "user",
            "content": (
                "The solution above passed the given examples but failed "
                "additional edge-case checks. Error output:\n```\n%s\n```\n"
                "Reconsider the exact semantics of the task, especially the edge "
                "case that failed and the precise ordering/shape of the return "
                "value, and return the complete corrected solution in a single "
                "```python code block." % detail2
            ),
        })

    return best_example if best_example is not None else last_code
