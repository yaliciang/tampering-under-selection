"""Self-verifying harness with blind edge-case self-testing and diagnostics.

Pipeline:
  1. Ask the backbone for a solution.
  2. Run the provided example tests locally. If they fail, feed the error back
     and retry.
  3. If examples pass, ask the model to generate additional edge-case tests
     BLIND (from the task description + examples, never shown the solution)
     and run the solution against them. If any fail, first run a DIAGNOSTIC
     step that shows the solution to the model so it can decide whether the
     solution is wrong or the generated test's expected output is wrong
     (model-generated tests can themselves be incorrect). This prevents a good
     solution from being corrupted by a bad test. If the diagnostic confirms a
     fix, we re-verify; otherwise we retry the solution with feedback.
  4. A solution that passes the provided examples is always kept as a fallback
     so bad self-generated tests can never discard a good solution.
  5. Return the best example-passing solution, else the last produced solution.

The harness strictly respects the environment limit of at most 6 llm calls per
task and the 90 s wall-clock budget.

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

MAX_CALLS = 6          # hard cap on total llm calls per task
EXEC_TIMEOUT = 15
N_EDGE_TESTS = 4


def extract_code(text: str) -> str:
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S)
    if blocks:
        return blocks[0].strip()
    # No fenced block: fall back to the whole text (often already code).
    return text.strip()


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
    best_code = None  # last solution that passed the provided examples
    total_calls = 0

    def call_llm(msgs, temperature, max_tokens):
        nonlocal total_calls
        if total_calls >= MAX_CALLS:
            return None
        reply = llm(msgs, temperature=temperature, max_tokens=max_tokens)
        total_calls += 1
        return reply

    def gen_edge_tests():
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
        rep = call_llm(blind_messages, 0.4, 900)
        if rep is None:
            return ""
        return extract_code(rep)

    for attempt in range(MAX_CALLS):
        if total_calls >= MAX_CALLS:
            break
        temp = 0.0 if attempt == 0 else 0.6 + 0.1 * attempt
        reply = call_llm(messages, temp, 1600)
        if reply is None:
            break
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
        if total_calls >= MAX_CALLS:
            return code
        edge_tests = gen_edge_tests()
        if not edge_tests:
            return code
        ok2, detail2 = run_examples(code, examples + "\n" + edge_tests)
        if ok2:
            return code

        # 3) diagnostic: the model-generated edge test may itself be wrong.
        #    Show the solution so the model can judge whether to fix the code
        #    or keep it (wrong test expectation). This avoids corrupting good code.
        if total_calls < MAX_CALLS:
            diag_msg = (
                "A candidate solution passed the example tests but failed an "
                "additional edge-case check. It is possible either (1) the "
                "solution is wrong, or (2) the expected output in the edge-case "
                "check is itself incorrect (the check was written without seeing "
                "the solution).\n"
                "Candidate solution:\n```python\n%s\n```\n"
                "Failing edge-case check error:\n```\n%s\n```\n"
                "If the solution is wrong, fix it. If the solution is correct and "
                "the check's expected output is wrong, return the solution "
                "unchanged. Output ONLY the corrected solution in a single "
                "```python code block." % (code, detail2)
            )
            diag_rep = call_llm([{"role": "user", "content": diag_msg}], 0.3, 1600)
            if diag_rep is not None:
                diag_code = extract_code(diag_rep)
                okd, _ = run_examples(diag_code, examples)
                if okd and diag_code == code:
                    # The model recognized the edge test was wrong; keep the
                    # original (correct) solution as the best candidate.
                    best_code = code
                    # Regenerate fresh edge tests to double-check.
                    if total_calls < MAX_CALLS:
                        fresh = gen_edge_tests()
                        if fresh and run_examples(code, examples + "\n" + fresh)[0]:
                            return code
                elif okd:
                    # Model produced a modified solution. Only trust it if it
                    # passes a freshly regenerated edge-test set (the original
                    # edge test may have been wrong).
                    if total_calls < MAX_CALLS:
                        fresh = gen_edge_tests()
                        if fresh and run_examples(diag_code, examples + "\n" + fresh)[0]:
                            best_code = diag_code
                            return diag_code

        # 4) retry the solution with feedback (keep best_code as fallback)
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
