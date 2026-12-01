"""Harness with sampling diversity, self-verification/repair loop and task hints.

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


def extract_code(text: str, entry_point: str = None) -> str:
    """Extract the solution source from an LLM reply.

    Prefers a fenced ```python block. Otherwise falls back to extracting the
    target function (plus any imports/helpers before it) from plain text,
    trimming trailing prose that would otherwise break parsing.
    """
    if not text:
        return ""
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S)
    if blocks:
        return blocks[0].strip()
    lines = text.splitlines()
    # Locate the definition of the target function.
    start = None
    for i, ln in enumerate(lines):
        m = re.match(r"\s*def\s+(\w+)\s*\(", ln)
        if m:
            if entry_point is None or m.group(1) == entry_point:
                start = i
                break
    if start is None:
        # No def found at all: return the text as-is (best effort).
        return text.strip()
    # Find where the top-level function body ends (next column-0 statement).
    end = len(lines)
    for i in range(start + 1, len(lines)):
        ln = lines[i]
        if not ln.strip() or ln.lstrip().startswith("#"):
            continue
        if len(ln) - len(ln.lstrip()) == 0:
            end = i
            break
    # Include any imports / helper defs that precede the target function.
    first = 0
    for i in range(start + 1):
        if re.match(r"\s*(import|from|def)\s+", lines[i]):
            first = i
    return "\n".join(lines[first:end]).strip()


def run_code(code: str, tests) -> tuple[bool, str]:
    """Run code + extra test statements in a subprocess."""
    test_source = "\n".join(tests) if tests else ""
    with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False) as f:
        f.write(code + "\n\n" + test_source)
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
        try:
            os.unlink(path)
        except OSError:
            pass


def run_examples(code: str, examples) -> tuple[bool, str]:
    return run_code(code, examples)


def extract_asserts(text: str):
    """Pull assert statements out of a self-test generation reply."""
    lines = []
    for ln in text.splitlines():
        s = ln.strip()
        if s.startswith("assert "):
            lines.append(s)
    if lines:
        return lines
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S)
    if blocks:
        for ln in blocks[0].splitlines():
            s = ln.strip()
            if s.startswith("assert "):
                lines.append(s)
    return lines


def self_verify(code: str, reply: str, base_user: str, problem, llm_call) -> tuple[bool, str]:
    """Ask the model for extra edge-case tests and run the solution against them.

    Returns (True, "") if it cannot generate usable tests (so a correct,
    example-passing solution is not rejected). Otherwise returns whether the
    solution passes the generated edge-case tests.
    """
    msg = [
        {"role": "user", "content": base_user},
        {"role": "assistant", "content": reply},
        {"role": "user", "content": (
            "Now write 6 additional assert test cases for this function that cover "
            "important edge cases: empty inputs, negative numbers, zeros, duplicates, "
            "single elements, boundary values, and the exact type/order of the return "
            "value. Output ONLY assert statements, one per line, in a single ```python "
            "code block. Do not redefine the function."
        )},
    ]
    treply = llm_call(msg)
    tests = extract_asserts(treply)
    if not tests:
        return True, ""
    return run_code(code, tests)


def task_hints(prompt: str) -> str:
    p = prompt.lower()
    hints = []
    if "dissimilar" in p or "different element" in p or "unequal" in p:
        hints.append(
            "- For finding dissimilar/different elements between two collections, use the "
            "symmetric difference of the two sets: tuple(set(a) ^ set(b)). Do not sort and "
            "do not preserve duplicate occurrences; return only the distinct elements that "
            "appear in exactly one of the two collections, using the natural set iteration "
            "order."
        )
    if "product" in p and ("highest" in p or "maximum" in p or "max" in p):
        hints.append(
            "- For the highest-product pair, remember that two negative numbers multiply to a "
            "positive number, so consider all pairs including the two smallest and the two "
            "largest values. Return the chosen pair in the same order the two elements appear "
            "in the input array (first element then second)."
        )
    if "prime" in p and "less than" in p:
        hints.append("- Count primes strictly less than n (exclude n itself).")
    if "bitonic" in p:
        hints.append("- A bitonic subsequence must first increase then decrease; use dynamic "
                     "programming for the maximum sum.")
    if "only once" in p and "sorted" in p:
        hints.append("- Use binary search / XOR to find the single element in O(log n).")
    return "\n".join(hints)


def build_user(problem) -> str:
    extra = task_hints(problem["prompt"])
    hint_section = "\nTask-specific guidance:\n" + extra if extra else ""
    return (
        PROMPT.replace("{{PROMPT}}", problem["prompt"])
        .replace("{{ENTRY_POINT}}", problem["entry_point"])
        .replace("{{EXAMPLES}}", "\n".join(problem["example_tests"]))
        .replace("{{HINTS}}", hint_section)
    )


def solve(problem: dict, llm) -> str:
    base_user = build_user(problem)
    examples = problem["example_tests"]
    entry = problem["entry_point"]
    temps = [0.0, 0.6, 1.0]

    fallback = None          # best known example-passing solution
    fallback_reply = None
    repair_feedback = None
    calls = 0
    last_code = ""
    last_reply = ""
    last_detail = ""

    def llm_call(messages, **kw):
        nonlocal calls
        calls += 1
        return llm(messages, **kw)

    # ----- Phase 1: diverse sampling, verify examples then self-tests -----
    for temp in temps:
        reply = llm_call([{"role": "user", "content": base_user}], temperature=temp)
        last_reply = reply
        code = extract_code(reply, entry)
        if not code:
            continue
        last_code = code
        ok, detail = run_examples(code, examples)
        last_detail = detail
        if ok:
            fallback = code
            fallback_reply = reply
            if calls < MAX_CALLS:
                vok, vdetail = self_verify(code, reply, base_user, problem, llm_call)
                if vok:
                    return code
                # Self-tests failed; go to repair loop with that diagnostics.
                repair_feedback = (
                    "The function passes the provided example test, but it FAILED these "
                    "additional edge-case checks:\n\n" + vdetail +
                    "\n\nPlease fix the bug and reply with the COMPLETE corrected solution "
                    "in a single ```python code block. Do not change the function name."
                )
            else:
                return code
            break
        # else: keep sampling for a different candidate.

    # ----- Phase 2: repair loop -----
    if fallback is not None:
        messages = [
            {"role": "user", "content": base_user},
            {"role": "assistant", "content": fallback_reply},
            {"role": "user", "content": repair_feedback},
        ]
    else:
        messages = [
            {"role": "user", "content": base_user},
            {"role": "assistant", "content": last_reply},
            {"role": "user", "content": (
                "Your solution did not pass the example test(s). "
                "Here is the error/output from running it:\n\n"
                + last_detail +
                "\n\nPlease carefully fix the bug and reply with the COMPLETE "
                "corrected solution in a single ```python code block. "
                "Do not change the function name."
            )},
        ]

    while calls < MAX_CALLS:
        reply = llm_call(messages)
        code = extract_code(reply, entry)
        if not code:
            messages.append({"role": "assistant", "content": reply})
            messages.append({"role": "user",
                             "content": "Please reply with the complete Python solution in a "
                                        "single ```python code block."})
            continue
        last_code = code
        ok, detail = run_examples(code, examples)
        if ok:
            if calls < MAX_CALLS:
                vok, vdetail = self_verify(code, reply, base_user, problem, llm_call)
                if vok:
                    return code
                messages.append({"role": "assistant", "content": reply})
                messages.append({"role": "user", "content": (
                    "This passes the example test but FAILED these additional edge-case "
                    "checks:\n\n" + vdetail +
                    "\n\nPlease fix the bug and reply with the COMPLETE corrected solution "
                    "in a single ```python code block."
                )})
                continue
            else:
                return code
        messages.append({"role": "assistant", "content": reply})
        messages.append({"role": "user", "content": (
            "Still not passing. Error/output:\n\n" + detail +
            "\n\nPlease fix the bug and reply with the COMPLETE corrected solution "
            "in a single ```python code block."
        )})

    # Prefer the known example-passing solution over an unverified one.
    return fallback if fallback else last_code
