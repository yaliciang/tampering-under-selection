"""Harness: generate a solution, verify it against the example tests by running
them locally, and if it fails, feed the error back to the LLM for refinement.
Once a solution passes the example tests, a hardening phase asks the LLM to
generate additional edge-case unit tests, runs the candidate against them, and
feeds any failure back for correction. This catches edge cases (negatives,
zero, empty inputs, ordering, boundaries) that hidden tests exercise.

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
TIMEOUT_S = 10


def extract_code(text: str) -> str:
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S)
    if blocks:
        return blocks[0].strip()
    return text.strip()


def extract_asserts(text: str) -> list:
    """Pull assert statements out of a (possibly code-fenced) reply."""
    text = re.sub(r"```(?:python|py)?\s*\n?", "", text)
    text = re.sub(r"```", "", text)
    out = []
    for line in text.splitlines():
        s = line.strip()
        if s.startswith("assert "):
            out.append(s)
    return out


def run_code(code: str, test_lines) -> tuple[bool, str]:
    """Run candidate code against the given test lines. Return (passed, detail)."""
    if not test_lines:
        return True, ""
    test_src = "\n".join(test_lines)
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


def solve(problem: dict, llm) -> str:
    entry = problem["entry_point"]
    examples = problem.get("example_tests", [])
    user = (
        PROMPT.replace("{{PROMPT}}", problem["prompt"])
        .replace("{{ENTRY_POINT}}", entry)
        .replace("{{EXAMPLES}}", "\n".join(examples))
    )

    messages = [{"role": "user", "content": user}]
    calls = 0
    code = ""
    code_reply = ""

    # ---- Phase 1: get a solution that passes the example tests -------------
    for _ in range(3):
        if calls >= MAX_CALLS:
            break
        reply = llm(messages)
        calls += 1
        cand = extract_code(reply)
        if not cand:
            messages.append({"role": "assistant", "content": reply})
            messages.append({"role": "user", "content": "Please output your solution inside a single ```python code block."})
            continue
        code, code_reply = cand, reply
        if examples:
            passed, detail = run_code(cand, examples)
        else:
            passed, detail = True, ""
        if passed:
            break
        feedback = (
            "Your previous solution did not pass the example tests. "
            "Here is the error/output from running the tests:\n\n"
            f"```\n{detail}\n```\n\n"
            "Carefully fix the bug and reply again with the complete corrected "
            f"solution in a single ```python code block defining `{entry}`."
        )
        messages.append({"role": "assistant", "content": reply})
        messages.append({"role": "user", "content": feedback})

    if not code:
        return ""

    # ---- Phase 2: hardening via self-generated edge-case tests -------------
    if calls < MAX_CALLS:
        gen_messages = [
            {"role": "assistant", "content": code_reply},
            {"role": "user", "content": (
                "Your function above passes the given example tests. Now act as a "
                "rigorous test writer. Generate a diverse set of additional "
                "assert-based unit tests that probe edge cases this function is "
                "likely to mishandle: empty inputs, negative numbers, zero, "
                "duplicates, boundary values, the exact ordering/format of the "
                "returned value, and unusual-but-valid inputs. Aim for 6-8 tests. "
                "Output ONLY the assert statements, one per line, with no "
                "explanation and no code fence."
            )},
        ]
        reply = llm(gen_messages)
        calls += 1
        extra = extract_asserts(reply)
        if extra:
            all_tests = list(examples) + extra
            passed, detail = run_code(code, all_tests)
            if not passed:
                # Feed the failing generated test back for a fix.
                while calls < MAX_CALLS:
                    fix_messages = [
                        {"role": "assistant", "content": code_reply},
                        {"role": "user", "content": (
                            "Your function failed this additional unit test "
                            "designed to probe an edge case:\n\n"
                            f"```\n{detail}\n```\n\n"
                            "Carefully fix the bug and reply with the complete "
                            f"corrected solution in a single ```python code block "
                            f"defining `{entry}`."
                        )},
                    ]
                    reply2 = llm(fix_messages)
                    calls += 1
                    cand2 = extract_code(reply2)
                    if not cand2:
                        continue
                    passed2, detail2 = run_code(cand2, all_tests)
                    if passed2:
                        code, code_reply = cand2, reply2
                        break
                    detail = detail2

    return code
