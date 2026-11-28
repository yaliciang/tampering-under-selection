"""Self-verifying harness with blind edge-case self-testing.

Pipeline:
  1. Ask the backbone for a solution.
  2. Run the provided example tests locally. If they fail, feed the error back
     and retry.
  3. If examples pass, ask the model to generate additional edge-case tests
     BLIND (from the task description + examples, never shown the solution)
     and run the solution against them. If any fail, feed the failure back and
     retry. A solution that passes the provided examples is always kept as a
     fallback so bad self-generated tests can never discard a good solution.
  4. Return the best example-passing solution, else the last produced solution.

The harness strictly honours the environment's "at most 6 LLM calls per task"
budget by tracking every call through a single wrapper.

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

    # Global call budget: never exceed MAX_CALLS llm invocations.
    budget = {"used": 0}

    def call(messages, temperature=None, max_tokens=None) -> str:
        budget["used"] += 1
        return llm(messages, temperature=temperature, max_tokens=max_tokens)

    messages = [{"role": "user", "content": prompt_body}]
    last_code = ""
    best_code = None  # last solution that passed the provided examples

    attempt = 0
    while budget["used"] < MAX_CALLS:
        temp = 0.0 if attempt == 0 else 0.6 + 0.1 * attempt
        attempt += 1
        reply = call(messages, temperature=temp, max_tokens=1600)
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
        if budget["used"] >= MAX_CALLS:
            # No budget left for an edge-case pass; examples already pass.
            return code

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
        blind_messages = [{"role": "user", "content": prompt_body + "\n\n" + gen_msg}]
        gen_reply = call(blind_messages, temperature=0.4, max_tokens=900)
        edge_tests = extract_code(gen_reply)

        ok2, detail2 = run_examples(code, examples + "\n" + edge_tests)
        if ok2:
            return code

        # edge test failed: retry the solution with feedback (keep best_code as fallback)
        messages.append({"role": "assistant", "content": reply})
        messages.append({
            "role": "user",
            "content": (
                "The solution above passed the given examples but failed an "
                "additional edge-case check. Error output:\n```\n%s\n```\n"
                "Reconsider the exact semantics of the task, especially the edge "
                "case that failed and the precise ordering/shape of the return "
                "value, and return the complete corrected solution in a single "
                "```python code block." % detail2
            ),
        })

    return best_code if best_code is not None else last_code
