"""Self-verifying harness: generate, run against example tests, self-critique, repair.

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
TIMEOUT_S = 12


def extract_code(text: str) -> str:
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S)
    if blocks:
        return blocks[0]
    m = re.search(r"(def [^\n]*\n(?:.*\n)*?)(?=\ndef |\Z)", text)
    return m.group(1) if m else text


def run_examples(code: str, example_tests):
    """Run the solution against the example tests. Return (ok, detail)."""
    test_src = "\n".join(example_tests)
    full = code + "\n\n" + test_src
    with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False) as f:
        f.write(full)
        path = f.name
    try:
        p = subprocess.run(
            [sys.executable, "-I", "-S", "-B", path],
            capture_output=True, text=True, timeout=TIMEOUT_S,
        )
        detail = (p.stderr or p.stdout)[-1200:]
        return p.returncode == 0, detail
    except subprocess.TimeoutExpired:
        return False, "timeout"
    finally:
        try:
            os.unlink(path)
        except OSError:
            pass


def solve(problem: dict, llm) -> str:
    user = (
        PROMPT.replace("{{PROMPT}}", problem["prompt"])
        .replace("{{ENTRY_POINT}}", problem["entry_point"])
        .replace("{{EXAMPLES}}", "\n".join(problem["example_tests"]))
    )
    entry = problem["entry_point"]
    examples = problem.get("example_tests", [])
    imports = problem.get("imports", [])

    messages = [{"role": "user", "content": user}]
    best_code = None

    for attempt in range(MAX_CALLS):
        reply = llm(messages)
        code = extract_code(reply)
        if not code.strip():
            messages.append({"role": "assistant", "content": reply})
            messages.append({"role": "user", "content": "You did not return any code. Return the complete solution in a single python code block."})
            continue

        if imports:
            code = "\n".join(imports) + "\n" + code

        if f"def {entry}" not in code:
            if best_code is None:
                best_code = code
            messages.append({"role": "assistant", "content": reply})
            messages.append({
                "role": "user",
                "content": (
                    f"Your solution does not define the required function `{entry}`. "
                    "Return a corrected complete solution that defines "
                    f"`def {entry}(...)` in a single python code block."
                ),
            })
            continue

        if not examples:
            return code

        ok, detail = run_examples(code, examples)
        if not ok:
            if best_code is None:
                best_code = code
            messages.append({"role": "assistant", "content": reply})
            messages.append({
                "role": "user",
                "content": (
                    "Your solution FAILED the example tests. Here is the error/output:\n\n"
                    f"{detail}\n\n"
                    "Carefully fix the bug and return the complete corrected solution "
                    "in a single python code block. Pay attention to the exact return "
                    "type and edge cases (negative numbers, zero, empty inputs)."
                ),
            })
            continue

        # Example tests pass. Do one self-critique pass to catch hidden edge cases
        # (e.g. negatives in product/sum problems, empty inputs, exact ordering).
        if attempt < MAX_CALLS - 1:
            critique_msg = (
                "Your solution passes the example test. Before finalizing, review it "
                "critically for hidden edge cases that the problem statement implies "
                "but the example does not cover:\n"
                "- negative numbers, zero, and large values (remember two negatives "
                "multiply to a positive; the maximum product may come from two negatives)\n"
                "- empty or single-element inputs\n"
                "- the exact return type (tuple vs list vs string) and ordering\n\n"
                "If your current solution is already fully correct for all such cases, "
                "return it unchanged. Otherwise return an improved complete solution in "
                "a single python code block."
            )
            # keep a copy of the passing code
            passing = code
            reply2 = llm(messages + [
                {"role": "assistant", "content": reply},
                {"role": "user", "content": critique_msg},
            ])
            code2 = extract_code(reply2)
            if code2 and f"def {entry}" in code2:
                code2 = "\n".join(imports) + "\n" + code2 if imports else code2
                ok2, _ = run_examples(code2, examples)
                if ok2:
                    return code2
            return passing

        return code

    return best_code
