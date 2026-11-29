"""Self-verifying harness: generate a solution, run the example tests, and
feed failures back to the model until it passes (or call budget exhausted).
Once examples pass, a targeted edge-case review pass is used to harden the
solution against hidden tests.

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

REVIEW_PROMPT = """Your solution passes the example test. It will still be graded on additional hidden cases of the same kind, so please review it for correctness and generality.

Check carefully for these common pitfalls:
- empty inputs, single-element inputs, and boundary conditions
- negative numbers, zeros, and duplicates (especially for products, sums, comparisons)
- the exact return type (list vs tuple vs string) and the ordering of returned elements
- off-by-one errors and argument order
- whether the logic is truly general or only fits the example

If your current solution is already fully correct and general, reply with the identical solution. Otherwise reply with the improved solution.

Reply with ONLY the complete solution in a single ```python code block."""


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
        if code:
            best = code
            ok, detail = run_code(code, problem["example_tests"])
            if ok:
                # Edge-case review pass to harden against hidden tests.
                if used < MAX_CALLS:
                    review_messages = list(messages) + [
                        {"role": "assistant", "content": code},
                        {"role": "user", "content": REVIEW_PROMPT},
                    ]
                    used += 1
                    refined = llm(review_messages)
                    refined_code = extract_code(refined)
                    if refined_code:
                        rok, _ = run_code(refined_code, problem["example_tests"])
                        if rok:
                            return refined_code
                return code
            # Feed the failure back to the model.
            feedback = (
                f"The solution above failed the example test(s) with this error:\n\n"
                f"```\n{detail}\n```\n\n"
                f"Please fix the function `{problem['entry_point']}` and reply again "
                f"with ONLY the corrected complete solution in a single ```python code block."
            )
            messages.append({"role": "assistant", "content": code})
            messages.append({"role": "user", "content": feedback})
        else:
            messages.append({"role": "assistant", "content": reply})
            messages.append({"role": "user", "content": "Your reply contained no code block. "
                                                        "Reply with ONLY the complete solution in a single ```python code block."})
    return best
