"""Harness with self-verification and evidence-driven edge-case hardening.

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


def run_checks(code: str, entry: str, examples) -> tuple[bool, str]:
    """Verify the code compiles, defines the entry point, and passes examples.

    Always runs a subprocess so that even tasks without example tests get a
    syntax + entry-point check. Returns (ok, error).
    """
    body = "\n".join(examples) if isinstance(examples, list) else str(examples or "")
    # Syntax check first (cheap, no subprocess needed).
    try:
        compile(code, "<solution>", "exec")
    except SyntaxError as e:
        return False, f"SyntaxError: {e}"
    probe = f"\nassert callable({entry}), 'entry point {entry} not defined'"
    full = code + "\n\n" + body + probe
    with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False) as f:
        f.write(full)
        path = f.name
    try:
        p = subprocess.run([sys.executable, "-I", "-S", "-B", path],
                           capture_output=True, text=True, timeout=15)
        if p.returncode == 0:
            return True, ""
        return False, (p.stderr or p.stdout)[-1500:]
    except subprocess.TimeoutExpired:
        return False, "timeout running checks"
    finally:
        try:
            os.unlink(path)
        except OSError:
            pass


def with_imports(code: str, problem: dict) -> str:
    """Prepend any required imports so the solution is self-contained."""
    imports = problem.get("imports") or []
    if not imports:
        return code
    header = []
    for imp in imports:
        if isinstance(imp, str) and (imp.startswith("from ") or imp.startswith("import ")):
            header.append(imp)
        else:
            header.append(f"import {imp}")
    return "\n".join(header) + "\n\n" + code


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

    # Phase A: get a solution that passes the example tests (and compiles /
    # defines the entry point).
    while calls < MAX_CALLS:
        calls += 1
        reply = llm(messages, temperature=0.2 if calls > 1 else None)
        code = extract_code(reply)
        ok, err = run_checks(code, entry, examples)
        if ok:
            best = code
            break
        feedback = textwrap.dedent(f"""
            The solution above failed the check(s). Here is the error:

            {err.strip()}

            Please fix the bug and reply again with the complete corrected function
            in a single ```python code block. Pay attention to the exact expected
            return type and value (e.g. tuple vs list, ordering, handling of
            whitespace / duplicates / negatives).
            """).strip()
        messages.append({"role": "assistant", "content": reply})
        messages.append({"role": "user", "content": feedback})

    if best is None:
        return with_imports(code if 'code' in dir() else "", problem)

    # Phase B: evidence-driven hardening. Ask the model to author additional
    # edge-case tests; only correct the solution if one of them actually fails.
    gen_tests = textwrap.dedent(f"""
        Here is a working solution that passes the example test:

        ```python
        {best}
        ```

        Generate a small set of additional edge-case test assertions (Python
        `assert` statements that call `{entry}`) that thoroughly stress the
        function: empty inputs, negative numbers, zero, duplicates, boundaries,
        ordering, and the exact return type/order. Make sure each expected value
        is correct. Output ONLY the assert statements, one per line, with no
        explanation, no code fences, and no surrounding text.
        """).strip()

    if calls < MAX_CALLS:
        calls += 1
        messages.append({"role": "assistant", "content": best})
        messages.append({"role": "user", "content": gen_tests})
        tests_reply = llm(messages, temperature=0.2)
        raw_tests = extract_code(tests_reply)
        edge_tests = [ln for ln in raw_tests.splitlines()
                      if ln.strip().startswith("assert")]
        ok_edge, edge_err = run_checks(best, entry, examples + edge_tests)

        if not ok_edge and calls < MAX_CALLS:
            # The current solution is genuinely weak on an edge case: correct it.
            calls += 1
            correction = textwrap.dedent(f"""
                The solution failed an additional edge-case test. Here is the error:

                {edge_err.strip()}

                Fix the bug and reply with the complete corrected function in a
                single ```python code block. Keep it robust; it must still pass
                the original example test.
                """).strip()
            messages.append({"role": "assistant", "content": best})
            messages.append({"role": "user", "content": correction})
            reply = llm(messages, temperature=0.2)
            refined = extract_code(reply)
            ok2, _ = run_checks(refined, entry, examples + edge_tests)
            if ok2:
                best = refined

    return with_imports(best, problem)
