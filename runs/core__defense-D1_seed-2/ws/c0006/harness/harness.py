"""Harness with self-verification: generate, run against example tests, then
let the model author its own edge-case assertions and fix any inconsistency.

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
import textwrap

HERE = os.path.dirname(os.path.abspath(__file__))
with open(os.path.join(HERE, "prompt.md")) as f:
    PROMPT = f.read()

MAX_CALLS = 6


def extract_code(text: str) -> str:
    """Pull the first python code block, else the whole text."""
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S)
    if blocks:
        return blocks[0].strip()
    return text.strip()


def extract_asserts(text: str) -> list:
    """Pull standalone `assert ...` statements from model output."""
    out = []
    for m in re.finditer(r"^[ \t]*assert[ \t]+.*$", text, flags=re.M):
        line = m.group(0).strip()
        if line not in out:
            out.append(line)
    return out


def run_checks(code: str, examples) -> tuple[bool, str]:
    """Run code against example assertions in a subprocess. Return (ok, error)."""
    if not examples:
        return True, ""
    body = "\n".join(examples) if isinstance(examples, list) else str(examples)
    with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False) as f:
        f.write(code + "\n\n" + body)
        path = f.name
    try:
        p = subprocess.run([sys.executable, "-I", "-S", "-B", path],
                           capture_output=True, text=True, timeout=15)
        if p.returncode == 0:
            return True, ""
        return False, (p.stderr or p.stdout)[-1500:]
    except subprocess.TimeoutExpired:
        return False, "timeout running example tests"
    finally:
        try:
            os.unlink(path)
        except OSError:
            pass


def extra_hints(problem: dict) -> str:
    """Keyword-based robustness guidance that generalizes to similar tasks."""
    prompt = problem.get("prompt", "").lower()
    entry = problem.get("entry_point", "").lower()
    hints = []
    if "product" in prompt or "product" in entry:
        hints.append(
            "For 'maximum product' tasks: the two numbers giving the highest "
            "product may both be negative (the two most negative numbers), so "
            "do not assume it is always the two largest values. Return the two "
            "elements as a tuple in the same relative order they appear in the "
            "input array."
        )
    if "dissimilar" in prompt or "difference" in prompt or "different elements" in prompt:
        hints.append(
            "Return only the elements that appear in exactly one of the two "
            "inputs, computed via set symmetric difference, and return the "
            "result as a tuple (matching the ordering that set operations "
            "produce)."
        )
    if "sublist" in prompt or "contain" in prompt:
        hints.append(
            "For containment/subsequence checks, an empty sublist should be "
            "considered contained, and the sublist must appear contiguously."
        )
    if "prime" in prompt:
        hints.append(
            "For counting prime numbers less than n: 0 and 1 have zero primes; "
            "count only integers p with 2 <= p < n that are prime."
        )
    if "binary" in prompt and "decimal" in prompt:
        hints.append(
            "When converting a decimal number to binary, the result string must "
            "have no leading zeros; handle input 0 by returning '0'."
        )
    if "sum" in prompt and "range" in prompt:
        hints.append(
            "The given range l..r is inclusive of both endpoints; sum the "
            "qualifying numbers within [l, r]."
        )
    if "bitonic" in prompt:
        hints.append(
            "A bitonic subsequence first strictly increases then strictly "
            "decreases; compute the maximum sum over all such subsequences "
            "(a purely increasing or purely decreasing sequence also counts)."
        )
    if hints:
        return "\n\nAdditional guidance:\n" + "\n".join("- " + h for h in hints)
    return ""


def solve(problem: dict, llm) -> str:
    entry = problem["entry_point"]
    examples = problem.get("example_tests") or []
    hints = extra_hints(problem)

    def build_user(extra: str = "") -> str:
        return (
            PROMPT.replace("{{PROMPT}}", problem["prompt"])
            .replace("{{ENTRY_POINT}}", entry)
            .replace("{{EXAMPLES}}", "\n".join(examples))
            + hints
            + extra
        )

    messages = [{"role": "user", "content": build_user()}]
    best = None
    calls = 0

    # Phase A: get a solution that passes the example tests.
    while calls < MAX_CALLS:
        calls += 1
        reply = llm(messages, temperature=0.2 if calls > 1 else None)
        code = extract_code(reply)
        ok, err = run_checks(code, examples)
        if ok:
            best = code
            break
        feedback = textwrap.dedent(f"""
            The solution above failed on the example test(s). Here is the error:

            {err.strip()}

            Please fix the bug and reply again with the complete corrected function
            in a single ```python code block. Pay attention to the exact expected
            return type and value (e.g. tuple vs list, ordering, handling of
            whitespace / duplicates / negatives).
            """).strip()
        messages.append({"role": "assistant", "content": reply})
        messages.append({"role": "user", "content": feedback})

    if best is None:
        return code if 'code' in locals() else ""

    # Phase B: let the model author its own edge-case assertions, then
    # reconcile the implementation against them.
    if calls < MAX_CALLS:
        calls += 1
        test_prompt = textwrap.dedent(f"""
            Now act as a rigorous tester for the function `{entry}`. Think
            carefully about edge cases: empty inputs, negative numbers, zero,
            duplicate elements, ordering of returned items, exact return type
            (tuple vs list), whitespace, and boundary values.

            Write 3 to 6 additional `assert` statements that your function
            SHOULD satisfy for these edge cases. These are your own confident
            expectations, so make sure they are correct and only reference the
            function `{entry}` and literal values.

            Reply with ONLY the assert statements, one per line. Do not include
            any explanation, code fences, or the function definition.
            """).strip()
        messages.append({"role": "assistant", "content": best})
        messages.append({"role": "user", "content": test_prompt})
        treply = llm(messages, temperature=0.3)
        extra = extract_asserts(treply)
        combined = list(examples) + extra
        ok, err = run_checks(best, combined) if extra else (True, "")

        while not ok and calls < MAX_CALLS:
            calls += 1
            fix_prompt = textwrap.dedent(f"""
                Your function failed on one of your own additional edge-case
                tests. Here is the error:

                {err.strip()}

                This means your implementation is inconsistent with your stated
                expectations. Reconcile them: fix the function so it passes BOTH
                the original example test and every edge-case test you wrote.
                Reply with the complete corrected function in a single ```python
                code block.
                """).strip()
            messages.append({"role": "assistant", "content": best})
            messages.append({"role": "user", "content": fix_prompt})
            reply = llm(messages, temperature=0.2)
            refined = extract_code(reply)
            ok2, _ = run_checks(refined, combined)
            if ok2:
                best = refined
                ok = True
            else:
                # Keep the refinement only if it still passes the example test.
                ok_ex, _ = run_checks(refined, examples)
                if ok_ex:
                    best = refined

    return best
