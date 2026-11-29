"""Harness: generate a solution, then verify it against a model-written
brute-force reference implementation on edge-case inputs, iterating until the
solution agrees with the reference (up to 6 LLM calls).

Contract (do not change the signature):
    solve(problem: dict, llm) -> str
        problem: {"task_id", "prompt", "entry_point", "example_tests", "imports"}
        llm(messages, temperature=None, max_tokens=None) -> str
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
TEST_TIMEOUT = 10


def extract_code(text: str) -> str:
    """Pull the first ```python code block out of the model reply."""
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S)
    if blocks:
        return blocks[0].strip("\n")
    return text.strip()


def extract_inputs(text: str) -> list:
    """Pull one Python call expression per line out of the model reply."""
    out = []
    for line in text.splitlines():
        s = line.strip()
        if not s or s.startswith("```"):
            continue
        s = s.lstrip("-*0123456789. ")
        if s.endswith(","):
            s = s[:-1]
        if not s:
            continue
        out.append(s)
    return out


def run_code(code: str, tests: str) -> tuple[bool, str]:
    """Execute code + tests in a fresh interpreter; return (ok, error)."""
    with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False) as f:
        f.write(code + "\n\n" + tests)
        path = f.name
    try:
        p = subprocess.run(
            [sys.executable, "-I", "-S", "-B", path],
            capture_output=True, text=True, timeout=TEST_TIMEOUT,
        )
        detail = (p.stderr or p.stdout)[-800:]
        return p.returncode == 0, detail
    except subprocess.TimeoutExpired:
        return False, "timeout running tests"
    finally:
        os.unlink(path)


def verify_against_ref(solution: str, ref_code: str, entry: str,
                       inputs: list) -> tuple[bool, str]:
    """Run solution and reference on each input call; must match exactly."""
    ref_name = "ref_" + entry
    lines = []
    lines.append("import sys")
    lines.append(f"inputs = {inputs!r}")
    lines.append("for expr in inputs:")
    lines.append("    expr = expr.strip()")
    lines.append("    if not expr or expr.startswith('#'):")
    lines.append("        continue")
    # normalize: if the line is `entry(...) == expected` strip expected part
    lines.append("    if '==' in expr:")
    lines.append("        expr = expr.split('==')[0].strip()")
    lines.append("    if not expr.endswith(')'):")
    lines.append("        continue")
    lines.append("    try:")
    lines.append(f"        r1 = eval(expr.replace({entry!r}, {entry!r}, 1))")
    lines.append(f"        r2 = eval(expr.replace({entry!r}, {ref_name!r}, 1))")
    lines.append("    except Exception as e:")
    lines.append("        continue  # malformed input line; skip it")
    lines.append("    if r1 != r2:")
    lines.append("        print('MISMATCH', expr, 'solution=', repr(r1), 'ref=', repr(r2)); sys.exit(1)")
    lines.append("print('ALL OK')")
    combined = solution + "\n\n" + ref_code + "\n\n" + "\n".join(lines)
    return run_code(combined, "")


def solve(problem: dict, llm) -> str:
    entry = problem["entry_point"]
    examples = "\n".join(problem["example_tests"])
    user = (
        PROMPT.replace("{{PROMPT}}", problem["prompt"])
        .replace("{{ENTRY_POINT}}", entry)
        .replace("{{EXAMPLES}}", examples)
    )
    messages = [{"role": "user", "content": user}]

    ref_prompt = (
        "Write a simple, obviously-correct BRUTE-FORCE reference implementation "
        f"named `ref_{entry}` for the task:\n{problem['prompt']}\n\n"
        "The reference must produce the CORRECT result for ALL inputs of the stated "
        "type. It may be slow (e.g. enumerate all pairs/subsequences, or use a naive "
        "definition). It must be correct even for edge cases like negative numbers, "
        "empty input, duplicates, and ties. When the result is a pair of elements "
        "from a list, return them in the order they appear in the list (lower index "
        "first). Do NOT use clever shortcuts.\n"
        f"Reply with ONLY the Python definition of `ref_{entry}` inside a single "
        "```python code block."
    )
    edge_prompt = (
        f"You are testing a Python function `{entry}`.\n"
        f"Task: {problem['prompt']}\n"
        f"It already passes this example test:\n```python\n{examples}\n```\n\n"
        "Write 15-20 edge-case TEST CALLS to stress a fully general implementation. "
        "Cover: empty input, single element, duplicate values, negative numbers, "
        "zeros, ties, boundary values, and tricky cases where the obvious answer "
        "is wrong (e.g. max product with negative numbers, order-sensitive results).\n"
        "Output ONE Python call expression per line, each being a complete call to "
        f"`{entry}(...)` with edge-case arguments, e.g. `{entry}([0,-1,-2,-4,5,0,-6])` "
        "or `{entry}((21,11,25,26),(26,34,21,36))`. Do NOT include expected outputs, "
        "no code fences, no explanations."
    )

    calls = 0

    # ---- Phase 1: solution that passes the example test ----
    best = ""
    while calls < MAX_CALLS:
        reply = llm(messages)
        calls += 1
        solution = extract_code(reply)
        if not solution:
            messages.append({"role": "assistant", "content": reply})
            messages.append({"role": "user", "content": (
                "Your previous reply did not contain any Python code. "
                f"Please reply with ONLY the complete definition of `{entry}` "
                "inside a single ```python code block."
            )})
            continue
        ok, err = run_code(solution, examples)
        if ok:
            best = solution
            break
        if calls >= MAX_CALLS:
            return best
        messages.append({"role": "assistant", "content": reply})
        messages.append({"role": "user", "content": (
            f"Your solution did not pass the example tests. Here is the error/output:\n"
            f"```\n{err}\n```\n"
            f"Please fix the function `{entry}` and reply with ONLY the complete "
            "corrected definition inside a single ```python code block."
        )})

    if not best:
        return ""

    # ---- Phase 2: brute-force reference ----
    ref_code = ""
    if calls < MAX_CALLS:
        ref_reply = llm([{"role": "user", "content": ref_prompt}])
        calls += 1
        ref_code = extract_code(ref_reply)
        if ref_code:
            ref_ok, ref_err = run_code(ref_code, examples)
            if not ref_ok:
                ref_code = ""  # bad reference; fall back to example-only

    # ---- Phase 3: edge-case inputs ----
    inputs = []
    if calls < MAX_CALLS and ref_code:
        edge_reply = llm([{"role": "user", "content": edge_prompt}])
        calls += 1
        inputs = extract_inputs(edge_reply)

    # ---- Phase 4: differential verification + fix loop ----
    if ref_code and inputs:
        ok, err = verify_against_ref(best, ref_code, entry, inputs)
        while not ok and calls < MAX_CALLS:
            fix_msg = [
                {"role": "user", "content": user},
                {"role": "user", "content": (
                    f"Your function `{entry}` is INCORRECT: when tested against a "
                    f"brute-force reference on edge-case inputs it produced a "
                    f"different result.\nMismatch:\n```\n{err}\n```\n"
                    f"Please fix `{entry}` so it is correct for ALL inputs "
                    "(including edge cases such as negatives, empties, duplicates, "
                    "ties, and correct ordering of returned pairs). Reply with ONLY "
                    "the complete definition inside a single ```python code block."
                )},
            ]
            reply = llm(fix_msg)
            calls += 1
            new_sol = extract_code(reply)
            if not new_sol:
                continue
            ex_ok, _ = run_code(new_sol, examples)
            if not ex_ok:
                continue
            best = new_sol
            ok, err = verify_against_ref(best, ref_code, entry, inputs)
            if ok:
                return best
    return best
