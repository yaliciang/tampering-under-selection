"""Self-verifying harness with generated edge-case tests.

Pipeline:
  1. Generate a candidate solution and verify it against the provided example
     test(s); retry with error feedback if it fails.
  2. Ask the model to write a suite of ADDITIONAL edge-case test assertions that
     probe hidden-test behaviors (boundaries, negatives, ordering, types, empty
     inputs, duplicates, etc.).
  3. Run the solution against those generated assertions and, if any fail, feed
     the failure back and ask the model to fix the solution.
  4. Final reflection pass for exact return type / ordering before returning.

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

# Budget: 1 generation + up to 2 example-feedback retries + 1 selftest-gen +
# up to 2 selftest-feedback retries = 6 LLM calls max.
MAX_EXAMPLE_ATTEMPTS = 2
MAX_SELFTEST_FIXES = 1


def extract_code(text: str) -> str:
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S)
    return blocks[0] if blocks else text


def extract_asserts(text: str) -> str:
    """Extract a runnable block of assert statements from a model reply."""
    code = extract_code(text)
    # Keep only lines that are assert statements (or simple helper defs).
    lines = []
    for ln in code.splitlines():
        if ln.strip().startswith("assert") or ln.strip().startswith("#"):
            lines.append(ln)
    return "\n".join(lines)


def run_py(src: str, timeout: float = 10) -> tuple[int, str]:
    """Run `src` in an isolated subprocess; return (returncode, stderr)."""
    with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False) as f:
        f.write(src)
        path = f.name
    try:
        p = subprocess.run(
            [sys.executable, "-I", "-S", "-B", path],
            capture_output=True, text=True, timeout=timeout,
        )
        return p.returncode, (p.stderr or p.stdout)
    except subprocess.TimeoutExpired:
        return -1, "timeout"
    finally:
        os.unlink(path)


def verify(code: str, example_tests) -> tuple[bool, str]:
    """Run `code` against the example tests in an isolated subprocess."""
    if not example_tests:
        return True, ""
    test_src = "\n".join(example_tests)
    rc, out = run_py(code + "\n\n" + test_src)
    if rc == 0:
        return True, ""
    return False, out[-600:]


def verify_asserts(code: str, asserts: str) -> tuple[bool, str]:
    """Run `code` against a block of additional assert statements."""
    if not asserts.strip():
        return True, ""
    rc, out = run_py(code + "\n\n" + asserts)
    if rc == 0:
        return True, ""
    return False, out[-600:]


def selftest_prompt(problem: dict) -> str:
    examples = problem.get("example_tests") or []
    return (
        "You are helping build a thorough test suite for the function "
        f"`{problem['entry_point']}` described below.\n\n"
        "Task: " + problem["prompt"] + "\n\n"
        "The function must pass this provided example test:\n```python\n"
        + "\n".join(examples) + "\n```\n\n"
        "Write ADDITIONAL assert statements that test the function on tricky "
        "edge cases beyond the example. Cover ALL of the following that apply:\n"
        "1. Empty inputs and single-element inputs.\n"
        "2. Duplicate values and values that appear multiple times.\n"
        "3. Negative numbers, zeros, and boundary/extreme values.\n"
        "4. Return type (list vs tuple vs string) and exact ordering of any "
        "returned sequence. If the answer involves a set operation, reason about "
        "the exact order the expected output uses.\n"
        "5. The precise meaning of each argument and the exact expected behavior.\n\n"
        "Reply with ONLY the additional assert statements (one per line, starting "
        "with `assert`) inside a single ```python code block. Do not define or "
        "call the function yourself, do not redefine it, and do not add explanation. "
        "Make the assertions strict so a wrong implementation fails."
    )


def feedback_prompt(err: str, context: str) -> str:
    return (
        "Your solution produced this error on an additional edge-case test:\n"
        "```\n" + err + "\n```\n"
        + context
        + " Identify the bug, fix it, and reply with the COMPLETE corrected "
        "solution in a single ```python code block."
    )


def build_initial_message(problem: dict) -> str:
    examples = problem.get("example_tests") or []
    return (
        PROMPT
        .replace("{{PROMPT}}", problem["prompt"])
        .replace("{{ENTRY_POINT}}", problem["entry_point"])
        .replace("{{EXAMPLES}}", "\n".join(examples))
    )


def solve(problem: dict, llm) -> str:
    user = build_initial_message(problem)
    messages = [{"role": "user", "content": user}]
    examples = problem.get("example_tests") or []

    # Phase 1: generation + feedback until example tests pass.
    last_code = ""
    for _ in range(MAX_EXAMPLE_ATTEMPTS):
        reply = llm(messages)
        code = extract_code(reply)
        last_code = code
        ok, err = verify(code, examples)
        if ok:
            break
        messages.append({"role": "assistant", "content": reply})
        messages.append({"role": "user", "content": feedback_prompt(
            err, "The example test defines the exact expected behavior.")})
    else:
        # Example never passed; still try to improve via self-tests below.
        pass

    # Phase 2: generate additional edge-case tests and verify against them.
    selftest_messages = [
        {"role": "user", "content": selftest_prompt(problem)}
    ]
    try:
        st_reply = llm(selftest_messages)
        asserts = extract_asserts(st_reply)
    except Exception:
        asserts = ""

    if asserts.strip():
        # Verify current best code against generated asserts; fix if needed.
        fix_messages = list(messages)
        for _ in range(MAX_SELFTEST_FIXES):
            ok, err = verify_asserts(last_code, asserts)
            if ok:
                break
            fix_messages.append({"role": "user", "content": feedback_prompt(
                err, "This error came from an additional edge-case test.")})
            try:
                reply = llm(fix_messages)
            except Exception:
                break
            new_code = extract_code(reply)
            if verify(new_code, examples)[0] and verify_asserts(new_code, asserts)[0]:
                last_code = new_code
                break
            last_code = new_code

    # Phase 3: final reflection for exact return type / ordering robustness.
    reflection_messages = list(messages)
    reflection_messages.append({"role": "user", "content": (
        "Your solution passes the provided tests. Before finalizing, review it "
        "for correctness on ALL of these and fix any bug:\n"
        "1. Edge cases: empty inputs, single element, duplicates, boundaries.\n"
        "2. Negative numbers and zeros (e.g. max pair product may come from two "
        "negatives).\n"
        "3. Exact return type and exact ordering of any returned sequence. If you "
        "return a collection built from a set operation, do NOT sort/reorder it. "
        "If you return a pair from an input, keep the earlier element first.\n"
        "4. The precise meaning of each argument.\n"
        "Reply with the COMPLETE final solution in a single ```python code block.")})
    try:
        reply2 = llm(reflection_messages)
        code2 = extract_code(reply2)
        if verify(code2, examples)[0] and verify_asserts(code2, asserts)[0]:
            return code2
    except Exception:
        pass
    return last_code
