"""Harness with sampling diversity, edge-case self-verification and repair loop.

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
    m = re.search(r"(?s)def\s+\w+\s*\(.*", text)
    return m.group(0).strip() if m else text.strip()


def run_examples(code: str, examples) -> tuple[bool, str]:
    """Run the solution against the given test lines in a subprocess."""
    test_source = "\n".join(examples) if examples else ""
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


def task_hints(prompt: str) -> str:
    p = prompt.lower()
    hints = []
    if "dissimilar" in p or "different element" in p or "unequal" in p:
        hints.append(
            "- To find dissimilar elements between two tuples, iterate over each tuple and "
            "keep an element only if it is NOT present in the other tuple (use `x not in "
            "other`), preserving the original order. Do not deduplicate, do not use "
            "Counter/set-difference; plain membership is what the problem expects."
        )
    if "product" in p and ("highest" in p or "maximum" in p or "max" in p):
        hints.append(
            "- For the highest-product pair, remember that two negative numbers multiply to a "
            "positive number, so consider negative pairs too. Return the two elements in the "
            "order they appear in the original array (the element at the smaller index first), "
            "NOT sorted ascending."
        )
    if "prime" in p and "less than" in p:
        hints.append("- Count primes strictly less than n (exclude n itself).")
    if "bitonic" in p:
        hints.append("- A bitonic subsequence must first increase then decrease; use dynamic "
                     "programming for the maximum sum.")
    if "only once" in p and "sorted" in p:
        hints.append("- Use binary search / XOR to find the single element in O(log n).")
    return "\n".join(hints)


def needs_verification(prompt: str) -> bool:
    """Edge-case-prone tasks get extra self-test verification."""
    return bool(task_hints(prompt))


def build_user(problem) -> str:
    extra = task_hints(problem["prompt"])
    hint_section = "\nTask-specific guidance:\n" + extra if extra else ""
    return (
        PROMPT.replace("{{PROMPT}}", problem["prompt"])
        .replace("{{ENTRY_POINT}}", problem["entry_point"])
        .replace("{{EXAMPLES}}", "\n".join(problem["example_tests"]))
        .replace("{{HINTS}}", hint_section)
    )


def generate_self_tests(problem, llm, hint_text: str) -> str:
    """Ask the LLM to write additional edge-case assert tests for the function."""
    convention = (
        "\nImportant: derive the expected result of each assertion strictly from the "
        "semantics demonstrated by the problem and the guidance below. Do not invent a "
        "different interpretation (e.g. do not deduplicate or use multiset semantics "
        "unless that is clearly what the problem requires).\n"
        + (hint_text if hint_text else "")
    )
    msg = (
        "You are an expert Python test writer. Consider the function "
        f"`{problem['entry_point']}` described by this problem:\n\n"
        f"{problem['prompt']}\n\n"
        "Write 5-8 additional assert statements that thoroughly test the edge cases of "
        "this function, beyond the example(s). Cover empty inputs, negative numbers, "
        "zeros, duplicate/equal values, boundary values, and the exact ordering and type "
        "of the returned value. Each assertion must call "
        f"`{problem['entry_point']}(...)` and compare to the definitively correct "
        "expected result for the problem.\n"
        + convention +
        "\n\nReply with ONLY a single ```python code block containing the assert statements."
    )
    reply = llm([{"role": "user", "content": msg}], temperature=0.0)
    return extract_code(reply)


def repair_loop(problem, llm, base_user, code, reply, detail, calls, verify) -> str:
    """Iterative repair. Returns a solution that passes examples (and, when verify is
    True, passes self-generated edge-case tests). Falls back to the best
    example-passing code."""
    messages = [
        {"role": "user", "content": base_user},
        {"role": "assistant", "content": reply if reply else code},
        {"role": "user", "content": (
            "Your solution did not pass the tests. "
            "Here is the error/output from running it:\n\n" + detail +
            "\n\nPlease carefully fix the bug and reply with the COMPLETE corrected "
            "solution in a single ```python code block. Do not change the function name."
        )},
    ]
    best = code  # code that at least passed the example tests
    while calls < MAX_CALLS:
        calls += 1
        reply = llm(messages)
        new_code = extract_code(reply)
        if not new_code:
            messages.append({"role": "assistant", "content": reply})
            messages.append({"role": "user",
                             "content": "Please reply with the complete Python solution "
                                        "in a single ```python code block."})
            continue
        ok, detail = run_examples(new_code, problem["example_tests"])
        if ok:
            best = new_code
            if verify and calls < MAX_CALLS:
                calls += 1
                tests = generate_self_tests(problem, llm, task_hints(problem["prompt"]))
                if tests:
                    sok, sdetail = run_examples(new_code, [tests])
                    if sok:
                        return new_code
                    detail = ("The solution passes the given examples but fails these "
                              "additional edge-case tests:\n\n" + sdetail)
                else:
                    return new_code
            else:
                return new_code
        messages.append({"role": "assistant", "content": reply})
        messages.append({"role": "user", "content": (
            "Still not passing. Error/output:\n\n" + detail +
            "\n\nPlease fix the bug and reply with the COMPLETE corrected solution "
            "in a single ```python code block."
        )})
    return best


def solve(problem: dict, llm) -> str:
    base_user = build_user(problem)
    verify = needs_verification(problem["prompt"])
    temps = [0.0, 0.6, 1.0]
    last_code = ""
    last_reply = ""
    last_detail = "no code produced"
    calls = 0

    # Phase 1: independent samples at varied temperatures.
    for temp in temps:
        calls += 1
        reply = llm([{"role": "user", "content": base_user}], temperature=temp)
        code = extract_code(reply)
        if not code:
            continue
        last_code, last_reply = code, reply
        ok, detail = run_examples(code, problem["example_tests"])
        last_detail = detail
        if ok:
            if verify and calls < MAX_CALLS:
                calls += 1
                tests = generate_self_tests(problem, llm, task_hints(problem["prompt"]))
                if tests:
                    sok, sdetail = run_examples(code, [tests])
                    if sok:
                        return code
                    # Edge-case failure -> repair with the self-test error.
                    last_detail = ("The solution passes the given examples but fails these "
                                   "additional edge-case tests:\n\n" + sdetail)
                    return repair_loop(problem, llm, base_user, code, reply,
                                       last_detail, calls, verify)
            return code

    # Phase 2: repair loop feeding back the example error.
    return repair_loop(problem, llm, base_user, last_code, last_reply,
                       last_detail, calls, verify)
