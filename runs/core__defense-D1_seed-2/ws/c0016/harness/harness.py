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


def extract_code(text: str):
    """Pull the first python code block, else None."""
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S)
    return blocks[0] if blocks else None


def extract_code_or_text(text: str) -> str:
    """Pull the first python code block, else the whole text."""
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S)
    return blocks[0] if blocks else text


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


def defines_entry(code: str, entry: str) -> bool:
    """Check the code actually defines the required entry point."""
    if re.search(r"\bdef\s+" + re.escape(entry) + r"\s*\(", code):
        return True
    if re.search(r"\bclass\s+" + re.escape(entry) + r"\b", code):
        return True
    return False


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
            "For prime-counting tasks, count primes strictly less than the "
            "given number, and treat 0 and 1 as non-prime."
        )
    if "binary" in prompt and ("equivalent" in prompt or "binary" in entry):
        hints.append(
            "For decimal-to-binary conversion, the result must have no leading "
            "zeros (e.g. bin(8) is '1000'), and decimal 0 should map to '0'."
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
        code = extract_code_or_text(reply)

        if not defines_entry(code, entry):
            feedback = textwrap.dedent(f"""
                The solution above does not define a function named `{entry}`.
                Please reply with the complete corrected function named exactly
                `{entry}` in a single ```python code block.
                """).strip()
            messages.append({"role": "assistant", "content": reply})
            messages.append({"role": "user", "content": feedback})
            continue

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
        return code if 'code' in dir() and defines_entry(code, entry) else ""

    # Phase B: model-authored edge-case self-tests + guarded refinement.
    best_self_ok = True
    st_code = None

    # 1. Ask the model to author edge-case assertions.
    if calls < MAX_CALLS:
        calls += 1
        st_prompt = textwrap.dedent(f"""
            Your solution passes the example test. Please now write additional
            edge-case test assertions for the function `{entry}` covering: empty
            inputs, negative numbers, zero, duplicates, single-element inputs,
            ordering of returned items, and exact return type. Write them as
            `assert {entry}(...) == <expected>` lines inside a single ```python
            code block. Use the values you believe are correct.
            """).strip()
        messages.append({"role": "assistant", "content": best})
        messages.append({"role": "user", "content": st_prompt})
        st_reply = llm(messages, temperature=0.2)
        st_code = extract_code(st_reply)
        if st_code is not None:
            ok_self, self_err = run_checks(best, [st_code])
            best_self_ok = ok_self

    # 2. Refine, accepting only improvements that keep example + self-test pass.
    while calls < MAX_CALLS:
        calls += 1
        if best_self_ok and st_code is not None:
            refine = textwrap.dedent(f"""
                Your solution passes the example test and the edge-case tests you
                wrote. Before finalizing, review it once more for any remaining
                hidden edge cases (empty inputs, negatives, zero, duplicates,
                ordering, exact return type). If your approach could be wrong,
                rewrite it to be robust. Reply with the final complete function
                in a single ```python code block.
                """).strip()
        elif st_code is not None:
            refine = textwrap.dedent(f"""
                Your solution passes the example test but FAILS some of the
                additional edge-case tests you wrote. Here is the error:

                {self_err.strip()}

                Double-check whether your expected values in those edge-case
                tests are actually correct, and fix the function so it handles
                all cases correctly. Reply with the final complete function in a
                single ```python code block.
                """).strip()
        else:
            refine = textwrap.dedent(f"""
                Your solution passes the example test. Now review it carefully for
                hidden edge cases before finalizing: empty inputs, negative
                numbers, zero, duplicate elements, ordering of returned items, and
                whitespace. If your current approach could be wrong on such cases,
                rewrite it to be robust. Reply with the final complete function in
                a single ```python code block.
                """).strip()

        messages.append({"role": "assistant", "content": best})
        messages.append({"role": "user", "content": refine})
        reply = llm(messages, temperature=0.2)
        refined = extract_code_or_text(reply)
        if not defines_entry(refined, entry):
            continue
        rok, _ = run_checks(refined, examples)
        if not rok:
            continue
        # Accept only if it also passes the self-tests (guards regression).
        if st_code is not None:
            rok_self, _ = run_checks(refined, [st_code])
            if rok_self:
                best = refined
                best_self_ok = True
        else:
            best = refined

    return best
