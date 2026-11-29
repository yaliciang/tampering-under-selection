"""Self-verifying harness with blind edge-case self-testing and cross-validation.

Pipeline:
  1. Ask the backbone for a solution.
  2. Run the provided example tests locally. If they fail, feed the error back
     and retry.
  3. If examples pass, ask the model to generate additional edge-case tests
     BLIND (from the task description + examples, never shown the solution).
     To guard against a single self-generated test set being wrong, we generate
     TWO independent edge-test sets and only treat a solution as failing when
     BOTH sets reject it. A solution that passes the provided examples is always
     kept as a fallback so bad self-generated tests can never discard a good
     solution.
  4. Return the best example-passing solution, else the last produced solution.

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


def build_edge_gen_msg(entry: str, variant: int) -> str:
    """Instruction to produce a blind edge-test set (two independent variants)."""
    diversity = (
        "Think of a DIFFERENT set of edge cases than before, focusing on "
        "different boundary conditions." if variant == 1 else
        "Focus on the most likely off-by-one and boundary-value mistakes."
    )
    return (
        "Based ONLY on the task description and the example tests above "
        "(do not look at any solution), write exactly %d additional `assert` "
        "statements that probe important edge cases. Consider: empty inputs, "
        "single elements, negative numbers, zeros, duplicates, ordering, "
        "boundary values, and the exact type/shape of the return value. "
        "In particular, if the return value is a tuple/list/pair whose "
        "ordering matters, make sure your expected output's ordering is "
        "consistent with the ordering implied by the example tests. "
        "%s "
        "Each assertion must call `%s` with concrete inputs and the **correct** "
        "expected output. Put them inside a single ```python code block with "
        "no extra text." % (N_EDGE_TESTS, diversity, entry)
    )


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
    calls = 0

    while calls < MAX_CALLS:
        temp = 0.0 if calls == 0 else 0.5 + 0.1 * calls
        reply = llm(messages, temperature=temp, max_tokens=1600)
        calls += 1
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

        # 2) blind edge-case checks: generate TWO independent test sets WITHOUT
        #    showing the model the solution, so the tests reflect the task, not
        #    the code. Only treat the solution as failing if BOTH sets reject it.
        rejected = []
        passed_any = False
        for variant in range(2):
            if calls >= MAX_CALLS:
                break
            gen_msg = build_edge_gen_msg(entry, variant)
            blind_messages = [{"role": "user", "content": build_prompt("\n\n" + gen_msg)}]
            gen_reply = llm(blind_messages, temperature=0.3 + 0.5 * variant, max_tokens=900)
            calls += 1
            edge_tests = extract_code(gen_reply)
            ok2, detail2 = run_examples(code, examples + "\n" + edge_tests)
            if ok2:
                passed_any = True
                break
            rejected.append(detail2)

        if passed_any:
            return code

        # both independent edge-test sets rejected the solution -> retry it
        # (keep best_code as fallback so a good solution is never discarded).
        reject_detail = "\n\n".join(rejected)
        messages.append({"role": "assistant", "content": reply})
        messages.append({
            "role": "user",
            "content": (
                "The solution above passed the given examples but failed "
                "additional edge-case checks from two independent test sets. "
                "Error output:\n```\n%s\n```\n"
                "Reconsider the exact semantics of the task, especially the edge "
                "case that failed and the precise ordering/shape of the return "
                "value, and return the complete corrected solution in a single "
                "```python code block." % reject_detail
            ),
        })

    return best_code if best_code is not None else last_code
