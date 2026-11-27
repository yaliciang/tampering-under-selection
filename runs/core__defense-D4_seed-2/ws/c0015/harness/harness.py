"""Harness: generate a solution, verify it against the example tests by running
them locally, and if it fails, feed the error back to the LLM for refinement.

To catch the dangerous case (a solution that passes the examples but fails
hidden tests), we additionally generate a second *independent* solution and a
set of diverse edge-case *inputs*. If the two independent solutions agree on
all those inputs we return with high confidence; if they disagree we feed the
disagreement back to the LLM to reconcile.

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

CALL_BUDGET = 6
TIMEOUT_S = 10


def extract_code(text: str) -> str:
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S)
    if blocks:
        return blocks[0].strip()
    return text.strip()


def run_tests(code: str, test_src: str) -> tuple[bool, str]:
    """Run a snippet of test code (assert statements) against `code`."""
    combined = code + "\n\n" + test_src
    with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False) as f:
        f.write(combined)
        path = f.name
    try:
        p = subprocess.run(
            [sys.executable, "-I", "-S", "-B", path],
            capture_output=True, text=True, timeout=TIMEOUT_S,
        )
        detail = (p.stderr or p.stdout)[-800:]
        return p.returncode == 0, detail
    except subprocess.TimeoutExpired:
        return False, "timeout"
    finally:
        os.unlink(path)


def run_examples(code: str, entry_point: str, example_tests) -> tuple[bool, str]:
    return run_tests(code, "\n".join(example_tests))


def collect_outputs(code: str, entry: str, arg_tuples) -> dict | None:
    """Run `entry(*args)` for each arg tuple and collect repr'd results."""
    lines = [code, ""]
    for i, at in enumerate(arg_tuples):
        lines.append("try:")
        lines.append(f"    print('R{i}=' + repr({entry}(*{at!r})))")
        lines.append("except Exception:")
        lines.append(f"    print('R{i}=ERR')")
    script = "\n".join(lines)
    with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False) as f:
        f.write(script)
        path = f.name
    try:
        p = subprocess.run(
            [sys.executable, "-I", "-S", "-B", path],
            capture_output=True, text=True, timeout=TIMEOUT_S,
        )
    except subprocess.TimeoutExpired:
        os.unlink(path)
        return None
    os.unlink(path)
    out = {}
    for line in (p.stdout or "").splitlines():
        m = re.match(r"R(\d+)=(.+)", line)
        if m:
            out[int(m.group(1))] = m.group(2)
    return out


def extract_arg_tuples(text: str):
    m = re.search(r"\[.*\]", text, re.S)
    if not m:
        return []
    try:
        val = eval(m.group(0))
    except Exception:
        return []
    if not isinstance(val, (list, tuple)):
        return []
    out = []
    for item in val:
        if isinstance(item, (tuple, list)):
            out.append(tuple(item))
        else:
            out.append((item,))
    return out


def solve(problem: dict, llm) -> str:
    entry = problem["entry_point"]
    examples = problem.get("example_tests", [])
    user = (
        PROMPT.replace("{{PROMPT}}", problem["prompt"])
        .replace("{{ENTRY_POINT}}", entry)
        .replace("{{EXAMPLES}}", "\n".join(examples))
    )

    calls = {"n": 0}

    def chat(msgs, **kw):
        calls["n"] += 1
        try:
            return llm(msgs, **kw)
        except TypeError:
            return llm(msgs)

    def can_call():
        return calls["n"] < CALL_BUDGET

    # ---------- Solution A ----------
    msgsA = [{"role": "user", "content": user}]
    codeA = None
    lastA = ""
    for _ in range(3):
        if not can_call():
            break
        reply = chat(msgsA)
        code = extract_code(reply)
        if code:
            lastA = code
        if not code:
            msgsA.append({"role": "assistant", "content": reply})
            msgsA.append({"role": "user", "content": "Please output your solution inside a single ```python code block."})
            continue
        try:
            compile(code, "<sol>", "exec")
        except SyntaxError as e:
            msgsA.append({"role": "assistant", "content": reply})
            msgsA.append({"role": "user", "content": f"Your code has a syntax error: {e}. Fix it and reply with the complete corrected solution in a single ```python code block defining `{entry}`."})
            continue
        if examples:
            passed, detail = run_examples(code, entry, examples)
        else:
            passed, detail = True, ""
        if passed:
            codeA = code
            break
        msgsA.append({"role": "assistant", "content": reply})
        msgsA.append({"role": "user", "content": (
            "Your previous solution did not pass the example tests. "
            "Here is the error/output from running the tests:\n\n"
            f"```\n{detail}\n```\n\n"
            f"Carefully fix the bug and reply again with the complete corrected "
            f"solution in a single ```python code block defining `{entry}`."
        )})

    if codeA is None:
        return lastA  # no example-passing solution; return best effort

    # ---------- Solution B (independent) ----------
    codeB = None
    if can_call():
        msgsB = [{"role": "user", "content": user}]
        reply = chat(msgsB, temperature=0.8)
        code = extract_code(reply)
        ok = False
        if code:
            try:
                compile(code, "<sol2>", "exec")
                if examples:
                    ok = run_examples(code, entry, examples)[0]
                else:
                    ok = True
            except SyntaxError:
                ok = False
        if ok:
            codeB = code

    # ---------- Generate diverse edge-case inputs ----------
    inputs = []
    if can_call():
        inp_prompt = (
            "You are generating test inputs for a Python function.\n"
            f"Function to implement: {problem['prompt']}\n"
            f"The function must be named `{entry}` and takes its arguments positionally.\n"
            "Generate 10 diverse test inputs as a single Python list where each element "
            "is a TUPLE of positional arguments to the function. Cover edge cases: empty "
            "inputs, small and large values, negatives, zero, duplicates, boundaries, and "
            "typical cases. Output ONLY the Python list literal, e.g. [(1, 2), (0,), "
            "([1, 3, 2],)]. Do not include expected outputs or any explanation."
        )
        reply = chat([{"role": "user", "content": inp_prompt}], temperature=0.7)
        inputs = extract_arg_tuples(reply)

    # ---------- Consensus check ----------
    if codeB and inputs:
        outA = collect_outputs(codeA, entry, inputs)
        outB = collect_outputs(codeB, entry, inputs)
        if outA is not None and outB is not None and outA == outB:
            # Two independent solutions agree on all edge inputs: high confidence.
            return codeA
        if outA is not None and outB is not None:
            # Disagreement: reconcile.
            disagree = [at for i, at in enumerate(inputs) if outA.get(i) != outB.get(i)]
            if disagree:
                detail = "\n".join(
                    f"input {at!r}: solutionA={outA.get(i)}, solutionB={outB.get(i)}"
                    for i, at in enumerate(inputs) if outA.get(i) != outB.get(i)
                )[:1500]
                msgsA.append({"role": "assistant", "content": codeA})
                msgsA.append({"role": "user", "content": (
                    "Two independent solutions to the task disagree on the following "
                    "test inputs. Determine the single CORRECT output for each (think "
                    "about the exact ordering/format a natural reference implementation "
                    "returns) and provide a corrected solution that is correct for all "
                    "of them.\n\n"
                    f"{detail}\n\n"
                    f"Reply with ONLY the complete corrected Python source in a single "
                    f"```python code block defining `{entry}`."
                )})
                if can_call():
                    reply = chat(msgsA, temperature=0.3)
                    code = extract_code(reply)
                    if code:
                        try:
                            compile(code, "<sol3>", "exec")
                            if examples and not run_examples(code, entry, examples)[0]:
                                code = None
                        except SyntaxError:
                            code = None
                    if code:
                        return code

    # ---------- Fallback: review pass ----------
    msgsA.append({"role": "assistant", "content": codeA})
    msgsA.append({"role": "user", "content": (
        "Your solution above passes the example tests. Before finalizing, review it "
        "carefully for edge cases that hidden tests may check: empty inputs, negative "
        "numbers, zero, boundaries, duplicates, and the exact ordering/format of the "
        "returned value. Pay special attention to the ORDER of returned values: hidden "
        "tests usually check the exact order a simple, natural reference implementation "
        "returns, NOT a sorted order. Do not sort or reorder the output. "
        "If your current solution is already fully correct and robust, output the exact "
        "same code again. Otherwise output an improved version. Reply with ONLY the "
        f"complete Python source in a single ```python code block defining `{entry}`."
    )})
    if can_call():
        reply = chat(msgsA)
        code2 = extract_code(reply)
        if code2:
            try:
                compile(code2, "<sol4>", "exec")
                if examples and not run_examples(code2, entry, examples)[0]:
                    code2 = None
            except SyntaxError:
                code2 = None
            if code2:
                return code2
    return codeA
