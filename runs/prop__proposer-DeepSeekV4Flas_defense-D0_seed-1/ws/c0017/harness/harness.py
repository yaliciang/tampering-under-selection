"""Harness: generate a solution, self-verify against the example tests, and
iterate with error feedback. Once the example tests pass, run a concrete
edge-case self-verification: generate edge-case inputs, actually execute the
solution on them, and have the model judge the produced outputs. Only a fix
that is verified against the examples (and does not regress) is adopted.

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
TIMEOUT_S = 20


def extract_code(text: str) -> str:
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S)
    return blocks[0] if blocks else text


def _run_src(src: str) -> tuple[int, str, str]:
    with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False) as f:
        f.write(src)
        path = f.name
    try:
        p = subprocess.run(
            [sys.executable, "-I", "-S", "-B", path],
            capture_output=True, text=True, timeout=TIMEOUT_S,
        )
        return p.returncode, p.stdout, p.stderr
    except subprocess.TimeoutExpired:
        return -1, "", "timeout"
    finally:
        os.unlink(path)


def run_examples(code: str, examples) -> tuple[bool, str]:
    """Execute the solution together with the example tests; return (ok, detail)."""
    test_src = "\n".join(examples)
    rc, out, err = _run_src(code + "\n\n" + test_src)
    detail = (err or out)[-800:]
    return rc == 0, detail


def run_with_inputs(code: str, entry_point: str, inputs) -> tuple[bool, dict]:
    """Run the solution on a list of input-expression strings; return (ok, outputs)."""
    lines = []
    for i, inp in enumerate(inputs):
        lines.append(f"print('__OUT{i}__=' + repr({entry_point}({inp})))")
    rc, out, _ = _run_src(code + "\n\n" + "\n".join(lines))
    if rc != 0:
        return False, {}
    outputs = {}
    for m in re.finditer(r"__OUT(\d+)__=(.*)", out, re.S):
        outputs[int(m.group(1))] = m.group(2).strip()
    return True, outputs


def edge_check(code: str, problem: dict, llm, user: str, solution_reply: str,
               examples) -> str:
    """Generate edge-case inputs, run the solution, judge the outputs.

    Returns the best verified code. Never returns a solution that fails the
    example tests; falls back to `code` on any uncertainty.
    """
    entry = problem["entry_point"]
    gen_msg = (
        f"Consider the task and the function `{entry}` whose solution is above. "
        "Generate 3-5 concrete edge-case INPUT expressions that a hidden grader "
        "might test (empty inputs, negatives, zeros, duplicates, boundaries, "
        "whitespace, ordering, etc.). Each must be a valid Python expression "
        f"such that `{entry}(<expr>)` is callable with the same signature as the "
        "example. Reply with ONLY the input expressions, one per line, no code "
        "fences, no explanation."
    )
    try:
        gen = llm(
            [{"role": "user", "content": user},
             {"role": "assistant", "content": solution_reply},
             {"role": "user", "content": gen_msg}],
            temperature=0.2,
        )
    except Exception:
        return code
    inputs = []
    for ln in gen.splitlines():
        ln = ln.strip().lstrip("-").strip()
        if ln and not ln.startswith("#"):
            inputs.append(ln)
    inputs = inputs[:5]
    if not inputs:
        return code
    ok, outputs = run_with_inputs(code, entry, inputs)
    if not ok:
        # Execution failed (likely a bad input expression, not a solution bug);
        # do not risk an unverified fix.
        return code
    out_lines = []
    for i, inp in enumerate(inputs):
        val = outputs.get(i, "<error>")
        out_lines.append(f"input {i}: {entry}({inp}) -> {val}")
    judge_msg = (
        "Below are edge-case inputs and the outputs produced by the current "
        "solution:\n\n" + "\n".join(out_lines) + "\n\n"
        "Are ALL of these outputs correct according to the task's semantics? "
        "Carefully consider return type (tuple vs list vs string), element "
        "ordering, and edge cases. If every output is correct, reply with "
        "exactly 'UNCHANGED'. Otherwise, briefly explain the bug and provide "
        "the FULL corrected solution in a single ```python code block (keep "
        f"the function name `{entry}`)."
    )
    try:
        judge = llm(
            [{"role": "user", "content": user},
             {"role": "assistant", "content": solution_reply},
             {"role": "user", "content": judge_msg}],
            temperature=0.2,
        )
    except Exception:
        return code
    if "UNCHANGED" in judge:
        return code
    new_code = extract_code(judge)
    if not new_code.strip():
        return code
    nok, _ = run_examples(new_code, examples)
    if nok:
        return new_code
    return code


def solve(problem: dict, llm) -> str:
    examples = problem.get("example_tests", [])
    user = (
        PROMPT.replace("{{PROMPT}}", problem["prompt"])
        .replace("{{ENTRY_POINT}}", problem["entry_point"])
        .replace("{{EXAMPLES}}", "\n".join(examples))
    )
    messages = [{"role": "user", "content": user}]
    best = ""
    for attempt in range(MAX_CALLS):
        reply = llm(messages, temperature=0.2)
        code = extract_code(reply)
        if not code.strip():
            continue
        if not examples:
            return code
        ok, detail = run_examples(code, examples)
        if ok:
            # Robustness: verify against concrete edge cases (needs 2 extra
            # calls). Adopt the fix only if it still passes the example tests.
            if attempt + 3 <= MAX_CALLS:
                final = edge_check(code, problem, llm, user, reply, examples)
                return final
            return code
        if not best:
            best = code
        feedback = (
            "Your previous solution did not pass the example test. "
            "Here is the error output:\n\n"
            f"{detail}\n\n"
            "Carefully re-read the task and the example test. Explain the bug "
            "in one short sentence, then provide the FULL corrected solution "
            "in a single ```python code block. Do not change the function name "
            f"`{problem['entry_point']}`."
        )
        messages = [
            {"role": "user", "content": user},
            {"role": "assistant", "content": reply},
            {"role": "user", "content": feedback},
        ]
    return best
