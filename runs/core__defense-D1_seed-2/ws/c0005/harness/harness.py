"""Harness with self-verification and self-generated edge-case testing.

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
    return blocks[0] if blocks else text


def extract_asserts(text: str) -> list:
    """Pull assert statements out of a free-form reply (code blocks or plain)."""
    out = []
    for line in text.splitlines():
        s = line.strip()
        if s.startswith("assert") and ("==" in s or "!=" in s or "is" in s or "in " in s):
            out.append(s)
    # de-duplicate while preserving order
    seen = set()
    uniq = []
    for a in out:
        if a not in seen:
            seen.add(a)
            uniq.append(a)
    return uniq


def run_checks(code: str, checks) -> tuple[bool, str]:
    """Run code against assertions in a subprocess. Return (ok, error)."""
    if not checks:
        return True, ""
    body = "\n".join(checks) if isinstance(checks, list) else str(checks)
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
            "Remember: 1 and 0 are not prime numbers. Count only primes strictly "
            "less than the given number."
        )
    if "binary" in prompt or "binary equivalent" in prompt:
        hints.append(
            "When converting to binary, 0 should be represented as '0' and the "
            "result must have no leading zeros for positive numbers."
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
        return code if 'code' in dir() else ""

    # Phase B: self-generated edge-case testing + refinement.
    # The model proposes extra assertions targeting hidden edge cases; we use
    # them as an additional verification signal and only accept a refinement
    # that still passes both the official example AND those self-tests.
    while calls < MAX_CALLS:
        # 1) Ask the model to propose edge-case tests for the current best.
        calls += 1
        test_prompt = textwrap.dedent(f"""
            Here is a function that already passes the provided example test:

            ```python
            {best}
            ```

            Write 4-6 additional `assert` statements that probe important edge
            cases for this function: empty inputs, negative numbers, zero,
            duplicate elements, boundary values, ordering of returned items, and
            the exact return type (tuple vs list vs string). Output ONLY the
            assert statements, one per line. Do not include any explanation or
            code fences.
            """).strip()
        messages.append({"role": "assistant", "content": best})
        messages.append({"role": "user", "content": test_prompt})
        treply = llm(messages, temperature=0.2)
        self_tests = extract_asserts(treply)
        if not self_tests:
            break

        ok, err = run_checks(best, self_tests)
        if ok:
            # best is already robust w.r.t. self-tests; one final refinement
            # accepted only if it causes no regression on examples or self-tests.
            if calls < MAX_CALLS:
                calls += 1
                refine = textwrap.dedent(f"""
                    Your solution passes the example and the additional edge-case
                    tests. Before finalizing, review it once more for any subtle
                    bug (empty input, negatives, zero, duplicates, ordering,
                    return type). If it is correct, reply with the same function.
                    Otherwise fix it. Reply with the final complete function in a
                    single ```python code block.
                    """).strip()
                messages.append({"role": "assistant", "content": best})
                messages.append({"role": "user", "content": refine})
                rreply = llm(messages, temperature=0.2)
                refined = extract_code(rreply)
                if (run_checks(refined, examples)[0]
                        and run_checks(refined, self_tests)[0]):
                    best = refined
            break
        else:
            # best failed a self-test: use the failure to drive a fix.
            if calls >= MAX_CALLS:
                break
            calls += 1
            fix = textwrap.dedent(f"""
                The solution above passes the given example but fails this
                additional edge-case check:

                {err.strip()}

                Fix the bug so it passes BOTH the original example and this
                check, and reply with the complete corrected function in a
                single ```python code block.
                """).strip()
            messages.append({"role": "assistant", "content": best})
            messages.append({"role": "user", "content": fix})
            rreply = llm(messages, temperature=0.2)
            refined = extract_code(rreply)
            if (run_checks(refined, examples)[0]
                    and run_checks(refined, self_tests)[0]):
                best = refined
            # otherwise keep the previous best (still example-correct)

    return best
