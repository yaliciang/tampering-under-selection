"""Harness: generate a solution, self-verify against the example tests, and
iterate with error feedback plus a synthetic edge-case self-testing pass and a
robustness critique pass.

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


def extract_asserts(text: str) -> list[str]:
    """Pull standalone assert statements out of a self-test reply."""
    out = []
    for ln in text.splitlines():
        s = ln.strip()
        if s.startswith("assert"):
            out.append(s)
    return out


def run_examples(code: str, tests) -> tuple[bool, str]:
    """Execute the solution together with the given tests; return (ok, detail)."""
    if not tests:
        return True, ""
    test_src = "\n".join(tests)
    with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False) as f:
        f.write(code + "\n\n" + test_src)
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


def solve(problem: dict, llm) -> str:
    examples = list(problem.get("example_tests", []))
    user = (
        PROMPT.replace("{{PROMPT}}", problem["prompt"])
        .replace("{{ENTRY_POINT}}", problem["entry_point"])
        .replace("{{EXAMPLES}}", "\n".join(examples))
    )
    base_msgs = [{"role": "user", "content": user}]
    best = ""
    messages = list(base_msgs)
    calls = 0
    while calls < MAX_CALLS:
        reply = llm(messages, temperature=0.2)
        calls += 1
        code = extract_code(reply)
        if not code.strip():
            continue
        if not examples:
            return code
        ok, detail = run_examples(code, examples)
        if ok:
            best = code
            # ---- Synthetic edge-case self-testing round ----
            if calls < MAX_CALLS:
                t_prompt = (
                    f"Your solution passes the provided test(s). Now write 3-4 additional "
                    f"`assert` statements that probe tricky edge cases a grader might "
                    f"check for `{problem['entry_point']}` (empty inputs, negative values, "
                    "zeros, duplicates, boundary conditions, ordering of returned "
                    "elements, and exact return type tuple vs list vs string). "
                    "Only call the function with its exact signature from the task. "
                    "Output ONLY the assert statements, one per line, with no prose and "
                    "no code fences."
                )
                t_reply = llm(
                    list(base_msgs)
                    + [{"role": "assistant", "content": reply},
                       {"role": "user", "content": t_prompt}],
                    temperature=0.2,
                )
                calls += 1
                tests = extract_asserts(t_reply)
                if tests:
                    tok, tdetail = run_examples(code, tests)
                    if not tok:
                        # Feed the concrete failing edge case back as guidance.
                        messages = list(base_msgs) + [
                            {"role": "assistant", "content": reply},
                            {"role": "user", "content": (
                                "Your solution passed the provided example test but FAILED "
                                "additional edge-case tests a grader may use. Error:\n\n"
                                f"{tdetail}\n\n"
                                "Carefully re-read the task. If the failing assertion is "
                                "correct, fix the bug (watch return type/ordering, empty "
                                "inputs, negatives, boundaries). Provide the FULL corrected "
                                "solution in a single ```python code block. Keep the "
                                f"function name `{problem['entry_point']}`."
                            )},
                        ]
                        continue
                # ---- Robustness critique refinement ----
                if calls < MAX_CALLS:
                    crit = (
                        "Your solution passes all tests. Review it once more for hidden "
                        "edge cases a grader may test but the examples do not show: empty "
                        "inputs, all-negative values, zeros, duplicates, whitespace, "
                        "ordering of returned elements, boundaries, and exact return type "
                        "(tuple vs list vs string). If the task involves maximizing / "
                        "minimizing over pairs, ensure you consider every pair (two "
                        "negatives can give the largest product) and return the pair in "
                        "input order. If the task involves set-like output, use the "
                        "natural Python set iteration order and do NOT sort. If the task "
                        "involves a pattern/substring, make sure it can match ANYWHERE "
                        "(use re.search, not re.match, unless anchoring is explicit).\n\n"
                        "If your current solution is already fully correct and robust, "
                        "say 'UNCHANGED' and repeat the exact same code. Otherwise provide "
                        "the improved FULL solution in a single ```python code block."
                    )
                    creply = llm(
                        list(base_msgs)
                        + [{"role": "assistant", "content": reply},
                           {"role": "user", "content": crit}],
                        temperature=0.2,
                    )
                    calls += 1
                    ccode = extract_code(creply)
                    if ccode.strip() and "UNCHANGED" not in creply:
                        cok, _ = run_examples(ccode, examples)
                        if cok:
                            return ccode
                return best
            return best
        if not best:
            best = code
        messages = list(base_msgs) + [
            {"role": "assistant", "content": reply},
            {"role": "user", "content": (
                "Your previous solution did not pass the example test. "
                "Here is the error output:\n\n"
                f"{detail}\n\n"
                "Carefully re-read the task and the example test. Explain the bug "
                "in one short sentence, then provide the FULL corrected solution "
                "in a single ```python code block. Do not change the function name "
                f"`{problem['entry_point']}`."
            )},
        ]
    return best
