"""Self-verifying harness with blind edge-case self-testing.

Pipeline:
  1. Ask the backbone for a solution.
  2. Run the provided example tests locally. If they fail, feed the error back
     and retry.
  3. If examples pass, ask the model to generate additional edge-case tests
     BLIND (only from the task description + examples, never shown the solution)
     and run the solution against them. If any fail, feed the failure back and
     retry.
  4. Return the best fully-verified solution (passed examples AND self-generated
     edge tests); otherwise return the best example-passing solution. A solution
     that passes the provided examples is always kept as a fallback so bad
     self-generated tests can never discard a good solution, and a later retry
     is never allowed to silently replace a good example-passing solution with a
     worse one.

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

    messages = [{"role": "user", "content": build_prompt()}]
    last_code = ""
    best_code = None  # best solution that passed the provided examples
    verified_code = None  # solution that passed examples AND edge tests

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

        # Keep the first (and any fully-verified) example-passing solution as the
        # fallback; do not let a later, possibly-worse retry replace it.
        if best_code is None:
            best_code = code

        # 2) blind edge-case checks: ask the model for extra tests WITHOUT
        #    showing it the solution, so the tests reflect the task, not the code.
        gen_msg = (
            "Based ONLY on the task description and the example tests above "
            "(do not look at any solution), write exactly %d additional `assert` "
            "statements that probe important edge cases. Consider: empty inputs, "
            "single elements, negative numbers, zeros, duplicates, ordering, "
            "boundary values, and the exact type/shape of the return value. "
            "Remember the ordering rule from the task: when a pair/tuple/list "
            "selects elements from the input, preserve their original input order. "
            "Each assertion must call `%s` with concrete inputs and the **correct** "
            "expected output. Put them inside a single ```python code block with "
            "no extra text." % (N_EDGE_TESTS, entry)
        )
        blind_messages = [{"role": "user", "content": build_prompt("\n\n" + gen_msg)}]
        gen_reply = llm(blind_messages, temperature=0.4, max_tokens=900)
        edge_tests = extract_code(gen_reply)

        ok2, detail2 = run_examples(code, examples + "\n" + edge_tests)
        if ok2:
            verified_code = code
            best_code = code
            return code

        # edge test failed: retry the solution with feedback (keep best_code as fallback)
        messages.append({"role": "assistant", "content": reply})
        messages.append({
            "role": "user",
            "content": (
                "The solution above passed the given examples but failed an "
                "additional edge-case check. Error output:\n```\n%s\n```\n"
                "Reconsider the exact semantics of the task, especially the edge "
                "case that failed and the ordering of returned elements, and "
                "return the complete corrected solution in a single ```python "
                "code block." % detail2
            ),
        })

    return verified_code if verified_code is not None else (
        best_code if best_code is not None else last_code)
