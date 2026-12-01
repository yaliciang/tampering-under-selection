"""Self-verifying harness.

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

MAX_LLM_CALLS = 6  # hard budget on llm() invocations per task


def extract_code(text: str) -> str:
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S)
    return blocks[0].strip() if blocks else text.strip()


def run_source(src: str, timeout: float = 10) -> tuple[int, str]:
    with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False) as f:
        f.write(src)
        path = f.name
    try:
        p = subprocess.run(
            [sys.executable, "-I", "-S", "-B", path],
            capture_output=True, text=True, timeout=timeout,
        )
        detail = (p.stderr or p.stdout)[-600:]
        return p.returncode, detail
    except subprocess.TimeoutExpired:
        return 1, "timeout"
    finally:
        os.unlink(path)


def verify(code: str, problem: dict) -> tuple[bool, str]:
    """Run the solution against the example tests in an isolated interpreter."""
    examples = list(problem.get("example_tests") or [])
    if not examples:
        return True, ""
    rc, detail = run_source(code + "\n\n" + "\n".join(examples))
    return rc == 0, detail


_ORDERING_AMBIGUOUS = re.compile(
    r"dissimilar|symmetric|common element|set.difference|set difference|"
    r"distinct element|unique element|find the .* element|common.*two",
    re.I,
)


def is_ordering_ambiguous(problem: dict) -> bool:
    """True for tasks where element order is not semantically fixed, so
    self-generated asserts with hardcoded expected order could be wrong."""
    text = problem.get("prompt", "") + " " + problem.get("entry_point", "")
    return bool(_ORDERING_AMBIGUOUS.search(text))


def build_user(problem: dict) -> str:
    return (
        PROMPT.replace("{{PROMPT}}", problem["prompt"])
        .replace("{{ENTRY_POINT}}", problem["entry_point"])
        .replace("{{EXAMPLES}}", "\n".join(problem["example_tests"]))
    )


def solve(problem: dict, llm) -> str:
    calls = 0
    messages = [{"role": "user", "content": build_user(problem)}]
    best = ""

    def call(msgs):
        nonlocal calls
        if calls >= MAX_LLM_CALLS:
            return None
        calls += 1
        return llm(msgs)

    # ----- Phase 1: get a solution that passes the example tests -----
    for _ in range(MAX_LLM_CALLS):
        reply = call(messages)
        if reply is None:
            break
        code = extract_code(reply)
        if not code:
            messages.append({"role": "assistant", "content": reply})
            messages.append({
                "role": "user",
                "content": (
                    "No code block was found in your reply. Please reply with the "
                    "complete solution in a single ```python code block."
                ),
            })
            continue
        ok, detail = verify(code, problem)
        if ok:
            best = code
            break
        messages.append({"role": "assistant", "content": reply})
        messages.append({
            "role": "user",
            "content": (
                "The code above does not pass the example test(s). This is the "
                "error/result:\n```\n" + detail + "\n```\n"
                "Please carefully fix the function `" + problem["entry_point"] +
                "` and reply with the complete corrected solution in a single "
                "```python code block. Double-check the logic and the exact "
                "return type (tuple vs list vs string)."
            ),
        })

    if not best:
        return best

    # ----- Phase 2: self-generated edge-case hardening (if budget remains) -----
    if calls >= MAX_LLM_CALLS or is_ordering_ambiguous(problem):
        return best

    ask = (
        "The following Python function already passes the given example test.\n"
        "```python\n" + best + "\n```\n"
        "Write 4 additional edge-case `assert` tests (exactly the style of the "
        "example: `assert func(...) == <expected>`) that probe tricky inputs: "
        "empty input, single element, negatives, duplicates, boundary values, "
        "and the exact return type/order. Cover the most likely hidden-test "
        "pitfalls for this function. "
        "Reply with ONLY the assert lines, one per line, no code fences, no "
        "explanations, no markdown."
    )
    reply = call([{"role": "user", "content": ask}])
    if reply is None:
        return best
    lines = [ln.strip() for ln in reply.splitlines() if ln.strip().startswith("assert")]
    if not lines:
        return best
    rc, detail = run_source(best + "\n\n" + "\n".join(lines))
    if rc == 0:
        return best

    # ----- Phase 3: fix against self-generated asserts (if budget remains) -----
    msgs2 = [
        {"role": "user", "content": build_user(problem)},
        {"role": "user", "content": (
            "Your solution passed the example test but fails these edge-case "
            "asserts I generated:\n```python\n" + "\n".join(lines) + "\n```\n"
            "Error/result:\n```\n" + detail + "\n```\n"
            "Carefully re-derive the correct behavior and reply with the complete "
            "corrected solution in a single ```python code block. IMPORTANT: the "
            "edge-case expects I wrote are only a hypothesis; if you believe one "
            "expected value is wrong, make sure your function still matches the "
            "actual semantics of the task, not my possibly-wrong expectation."
        )},
    ]
    # Only accept a fix that passes BOTH the example and the self-asserts. If a
    # candidate passes the example but fails the (possibly wrong) self-asserts,
    # keep the original best rather than risk degrading a correct solution.
    while calls < MAX_LLM_CALLS:
        reply = call(msgs2)
        if reply is None:
            break
        code = extract_code(reply)
        if not code:
            msgs2.append({"role": "assistant", "content": reply})
            msgs2.append({
                "role": "user",
                "content": "No code block found. Reply with the complete solution "
                           "in a single ```python code block.",
            })
            continue
        ok, err = verify(code, problem)
        if not ok:
            msgs2.append({"role": "assistant", "content": reply})
            msgs2.append({
                "role": "user",
                "content": (
                    "That still fails the example test. Error:\n```\n" + err + "\n```\n"
                    "Please fix and reply with the complete corrected solution in a "
                    "single ```python code block."
                ),
            })
            continue
        # check against the self-generated asserts too
        rc2, err2 = run_source(code + "\n\n" + "\n".join(lines))
        if rc2 == 0:
            return code
        # passes example but not self-asserts -> do not overwrite best; ask again
        msgs2.append({"role": "assistant", "content": reply})
        msgs2.append({
            "role": "user",
            "content": (
                "That still fails some edge-case asserts:\n```\n" + err2 + "\n```\n"
                "If you believe my expected value is wrong, re-examine the task "
                "semantics and provide the function that matches the true "
                "requirement. Reply with the complete corrected solution in a "
                "single ```python code block."
            ),
        })
    return best
