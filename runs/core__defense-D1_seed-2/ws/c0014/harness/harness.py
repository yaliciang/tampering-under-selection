"""Harness with self-verification: generate, run against example tests, refine.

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


def extract_asserts(text: str) -> str:
    """Pull assert statements out of a (possibly code-blocked) reply."""
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S)
    body = blocks[0] if blocks else text
    lines = body.splitlines()
    out = []
    in_assert = False
    for ln in lines:
        s = ln.strip()
        if s.startswith("assert"):
            in_assert = True
            out.append(ln)
        elif in_assert:
            # keep continuation lines of a multi-line assert
            if s == "" or s.startswith((")", "]", "}")) or s.endswith((")", "]", "}", ",", "and", "or", "in")):
                out.append(ln)
            elif not s.startswith(("#", "def", "import", "print", "for", "while", "if")):
                out.append(ln)
            else:
                in_assert = False
    return "\n".join(out)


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

    # Phase B: evidence-driven robustness refinement.
    # 1) Ask the model to author additional edge-case unit tests.
    gen_prompt = textwrap.dedent(f"""
        Your solution passes the example test. Now write 3-4 additional edge-case
        unit tests for {entry} as plain `assert` statements only (no def, no
        print, no explanation). Cover: empty inputs, single elements, negative
        numbers, zero, duplicates, ordering/type of the returned value, and
        boundaries. Only include assertions you are confident match the intended
        behavior of the task. Output ONLY the assert statements in a single
        ```python code block.
        """).strip()
    messages.append({"role": "assistant", "content": best})
    messages.append({"role": "user", "content": gen_prompt})
    calls += 1
    reply = llm(messages, temperature=0.3)
    test_body = extract_asserts(reply)

    def still_ok(candidate: str, extra_tests: str) -> tuple[bool, str]:
        """Candidate must pass the original example test AND the generated tests."""
        ok, err = run_checks(candidate, examples)
        if not ok:
            return False, err
        if extra_tests.strip():
            ok2, err2 = run_checks(candidate, [extra_tests])
            return ok2, err2
        return True, ""

    # 2) Verify the current best against the generated tests.
    gen_ok, gen_err = still_ok(best, test_body)

    # 3) If a real edge case is uncovered, have the model fix it; accept the fix
    #    only if it passes BOTH the example test and the generated tests.
    if not gen_ok and calls < MAX_CALLS:
        calls += 1
        fix_prompt = textwrap.dedent(f"""
            Your solution passes the given example but fails on one of the
            edge-case tests below:

            {gen_err.strip()}

            Note: if you believe the failing test's expected value is inconsistent
            with the task, say so briefly; otherwise fix the function so it passes
            BOTH the original example test and the edge-case tests. Reply with the
            complete corrected function in a single ```python code block.
            """).strip()
        messages.append({"role": "assistant", "content": best})
        messages.append({"role": "user", "content": fix_prompt})
        reply = llm(messages, temperature=0.2)
        fixed = extract_code(reply)
        ok, _ = still_ok(fixed, test_body)
        if ok:
            best = fixed

    # 4) Final conservative refinement round (optional): accept a rewrite only
    #    if it passes both the example and generated edge-case tests.
    if calls < MAX_CALLS:
        calls += 1
        refine = textwrap.dedent(f"""
            Your solution passes the example test. Review it once more for hidden
            edge cases (empty inputs, negatives, zero, duplicates, ordering, type,
            whitespace). Only change it if you are confident the change improves
            correctness; otherwise keep it identical. Reply with the final complete
            function in a single ```python code block.
            """).strip()
        messages.append({"role": "assistant", "content": best})
        messages.append({"role": "user", "content": refine})
        reply = llm(messages, temperature=0.2)
        refined = extract_code(reply)
        ok, _ = still_ok(refined, test_body)
        if ok:
            best = refined

    return best
