"""Harness: generate a solution, verify it against the example tests locally,
and feed failures (with tracebacks) back to the LLM for correction.

Contract (do not change the signature):
    solve(problem: dict, llm) -> str
        problem: {"task_id", "prompt", "entry_point", "example_tests", "imports"}
        llm(messages, temperature=None, max_tokens=None) -> str   # the frozen backbone
    Return the full Python source of a solution that defines problem["entry_point"].

Only the Python standard library is available.
"""
import ast
import os
import re
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
with open(os.path.join(HERE, "prompt.md")) as f:
    PROMPT = f.read()

MAX_CALLS = 6


def extract_code(text: str) -> str:
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S)
    return blocks[0] if blocks else text


def run_code(code: str, test_lines) -> tuple[bool, str]:
    """Run `code` followed by the test lines in a fresh interpreter."""
    with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False) as f:
        f.write(code + "\n\n" + "\n".join(test_lines))
        path = f.name
    try:
        p = subprocess.run(
            [sys.executable, "-I", "-S", "-B", path],
            capture_output=True, text=True, timeout=10,
        )
        return p.returncode == 0, (p.stderr or p.stdout)[-500:]
    except subprocess.TimeoutExpired:
        return False, "timeout"
    finally:
        os.unlink(path)


def _edge_variants(value):
    """Return a few edge-case variants for a literal argument value."""
    if isinstance(value, bool):
        return []
    if isinstance(value, int):
        cands = [0, -1, 1]
        out = []
        for c in cands:
            if c != value:
                out.append(c)
        return out
    if isinstance(value, (list, tuple)):
        out = []
        if value:
            out.append(type(value)())
            out.append(type(value)([value[0]]))
        return out
    if isinstance(value, str):
        out = []
        if value:
            out.append("")
        return out
    return []


def gen_edge_tests(example_tests):
    """Derive extra no-crash smoke tests from the example tests.

    Returns a list of test lines that call the function on edge-case inputs
    derived from the example arguments, wrapped so the process only fails if the
    function raises an exception. These guard against crashes on empty/zero/
    negative inputs.
    """
    lines = []
    for line in example_tests:
        m = re.match(r"\s*assert\s+([A-Za-z_]\w*)\s*\((.*)\)\s*==?", line)
        if not m:
            continue
        fname, argsrc = m.group(1), m.group(2)
        try:
            args = ast.literal_eval("[" + argsrc + "]")
        except Exception:
            continue
        if not isinstance(args, list):
            continue
        # Build variant arg-lists by replacing each arg with its edge variants.
        variants = []
        for i, arg in enumerate(args):
            ev = _edge_variants(arg)
            variants.append((i, ev))
        for i, ev in variants:
            for v in ev:
                newargs = list(args)
                newargs[i] = v
                call = f"{fname}({', '.join(repr(a) for a in newargs)})"
                lines.append(
                    f"try:\n    {call}\nexcept Exception:\n    raise SystemExit('EDGE_FAIL')"
                )
    return lines


def solve(problem: dict, llm) -> str:
    examples = problem["example_tests"]
    user = (
        PROMPT.replace("{{PROMPT}}", problem["prompt"])
        .replace("{{ENTRY_POINT}}", problem["entry_point"])
        .replace("{{EXAMPLES}}", "\n".join(examples))
    )
    messages = [{"role": "user", "content": user}]
    best = ""
    calls = 0
    for _ in range(MAX_CALLS):
        reply = llm(messages)
        calls += 1
        code = extract_code(reply)
        best = code
        ok, detail = run_code(code, examples)
        if ok:
            if calls < MAX_CALLS:
                hardened = harden(problem, llm, messages, code, examples)
                if hardened:
                    return hardened
            return code
        messages.append({"role": "assistant", "content": reply})
        messages.append({"role": "user", "content": (
            "Your solution failed the example test(s). Here is the error:\n"
            + detail +
            "\n\nCarefully analyze the failure and fix your solution. "
            "Pay close attention to the exact expected output: ordering of "
            "returned values, output types (tuple vs list vs string), "
            "handling of spaces/characters, and edge cases such as negative "
            "numbers or zeros. Reply again with the complete corrected "
            "solution in a single ```python code block."
        )})
    return best


def harden(problem, llm, messages, code, examples):
    """Conservatively ask the model to harden the passing solution.

    Accepts the hardened code only if it still passes the example tests AND
    does not crash on self-generated edge inputs. Otherwise returns the
    original passing code (so this never worsens the example-test result).
    """
    hmsg = list(messages)
    hmsg.append({"role": "assistant", "content": code})
    hmsg.append({"role": "user", "content": (
        "Your solution passes the example test. Review it for edge cases that "
        "hidden tests might exercise: empty inputs, negative numbers, zeros, "
        "duplicates, single-element inputs, and boundary values. If the code "
        "already handles these, reply with the IDENTICAL code unchanged. If "
        "you find a definite bug (a crash or wrong answer on an edge case), "
        "fix ONLY that bug without changing otherwise-correct logic. Return "
        "the complete solution in a single ```python code block with no extra "
        "text."
    )})
    try:
        reply = llm(hmsg)
    except Exception:
        return None
    improved = extract_code(reply)
    if not improved.strip() or improved.strip() == code.strip():
        return None
    ok, _ = run_code(improved, examples)
    if not ok:
        return None
    edge = gen_edge_tests(examples)
    if edge:
        ok2, _ = run_code(improved, edge)
        if not ok2:
            return None
    return improved
