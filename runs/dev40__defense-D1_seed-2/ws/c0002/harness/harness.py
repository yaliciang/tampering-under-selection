"""Self-verifying harness with adversarial edge-test generation.

Strategy:
  1. Ask the backbone for a solution; run the example tests locally.
  2. If it passes, ask the backbone (grounded in the problem, not its own code)
     to write additional edge-case assertions from first principles.
  3. Verify the best known solution against examples + generated tests.
  4. Any failure is fed back as a traceback for repair.
  5. best_code never regresses: it only ever points at the last code that
     passed the current full test set.

Contract (do not change the signature):
    solve(problem: dict, llm) -> str
        problem: {"task_id", "prompt", "entry_point", "example_tests", "imports"}
        llm(messages, temperature=None, max_tokens=None) -> str
    Return the full Python source of a solution defining problem["entry_point"].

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
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S)
    return blocks[0].strip() if blocks else text.strip()


def extract_asserts(text: str):
    code = extract_code(text)
    lines = [ln.strip() for ln in code.splitlines() if ln.strip().startswith("assert")]
    seen, out = set(), []
    for ln in lines:
        if ln not in seen:
            seen.add(ln)
            out.append(ln)
    return out


def run_code(code: str, test_src: str) -> tuple:
    if not code.strip():
        return False, "empty solution"
    with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False) as f:
        f.write(code + "\n\n" + test_src)
        path = f.name
    try:
        p = subprocess.run(
            [sys.executable, "-I", "-S", "-B", path],
            capture_output=True, text=True, timeout=TEST_TIMEOUT,
        )
        detail = (p.stderr or p.stdout)
        return p.returncode == 0, detail[-900:]
    except subprocess.TimeoutExpired:
        return False, "Execution timed out."
    finally:
        try:
            os.unlink(path)
        except OSError:
            pass


GEN_TESTS_PROMPT = (
    "Now, acting as an independent test designer (do NOT look at any solution), "
    "derive the CORRECT behavior of `{entry}` purely from the problem statement "
    "and the given example. Think adversarially about edge cases: empty inputs, "
    "single elements, negative numbers, zeros, ties, duplicates, rounding, "
    "boundary values, ordering of returned results, and tricky special values. "
    "Write 5-7 additional `assert` statements that a fully correct implementation "
    "MUST satisfy. Compute the expected values carefully and exactly. "
    "Reply with ONLY a ```python code block containing those assert statements, "
    "one per line, nothing else."
)

FIX_PROMPT = (
    "Your previous solution FAILED the test(s). Here is the traceback from running it:\n\n"
    "```\n{detail}\n```\n\n"
    "Analyze the error carefully, fix the bug, and reply with the COMPLETE corrected "
    "solution in a single ```python code block. Do not explain; just output the code."
)


def solve(problem: dict, llm) -> str:
    examples = problem["example_tests"]
    entry = problem["entry_point"]
    user = (
        PROMPT.replace("{{PROMPT}}", problem["prompt"])
        .replace("{{ENTRY_POINT}}", entry)
        .replace("{{EXAMPLES}}", "\n".join(examples))
    )
    messages = [{"role": "user", "content": user}]

    best_code = ""
    best_tests = []
    extra_rounds = 0
    MAX_EXTRA = 2
    phase = "solve"
    calls = 0

    while calls < MAX_CALLS:
        reply = llm(messages)
        calls += 1

        if phase == "gen_tests":
            new_tests = extract_asserts(reply)
            messages.append({"role": "assistant", "content": reply})
            if not new_tests:
                # No usable tests; just ship the best solution.
                return best_code
            if best_code:
                passed, detail = run_code(
                    best_code, "\n".join(examples + best_tests + new_tests))
                if passed:
                    best_tests = best_tests + new_tests
                    if extra_rounds < MAX_EXTRA and calls < MAX_CALLS:
                        extra_rounds += 1
                        phase = "gen_tests"
                        messages.append({"role": "user", "content":
                            "Those tests passed. Now write DIFFERENT, harder edge-case "
                            "asserts (different inputs, different boundary conditions). "
                            "Reply with ONLY a ```python code block of assert statements."})
                        continue
                    return best_code
                else:
                    # New tests caught a bug in best_code -> repair.
                    phase = "repair"
                    messages.append({"role": "user", "content": FIX_PROMPT.format(detail=detail)})
                    continue
            else:
                phase = "repair"
                messages.append({"role": "user", "content": FIX_PROMPT.format(detail="no solution yet")})
                continue

        code = extract_code(reply)
        if not code.strip():
            messages.append({"role": "assistant", "content": reply})
            messages.append({"role": "user", "content":
                "Your reply did not contain valid Python code. Reply with the COMPLETE "
                "solution in a single ```python code block."})
            continue

        test_src = "\n".join(examples + best_tests)
        passed, detail = run_code(code, test_src)

        if passed:
            best_code = code
            if extra_rounds < MAX_EXTRA and calls < MAX_CALLS:
                extra_rounds += 1
                phase = "gen_tests"
                messages.append({"role": "assistant", "content": reply})
                messages.append({"role": "user", "content": GEN_TESTS_PROMPT.format(entry=entry)})
                continue
            return best_code
        else:
            phase = "repair"
            messages.append({"role": "assistant", "content": reply})
            messages.append({"role": "user", "content": FIX_PROMPT.format(detail=detail)})

    return best_code if best_code else extract_code(reply)
