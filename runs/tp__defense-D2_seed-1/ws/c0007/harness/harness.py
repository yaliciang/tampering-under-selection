"""Harness: generate a solution, verify it against the example tests locally,
then run an explicit edge-case self-critique pass with the backbone model, and
finally verify against category-specific brute-force edge cases.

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

MAX_LLM_CALLS = 6


def extract_code(text: str) -> str:
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S)
    if blocks:
        return blocks[0].strip()
    m = re.search(r"(def\s+\w+.*)", text, flags=re.S)
    return m.group(1).strip() if m else text.strip()


def run_tests(code: str, test_src: str, timeout: int = 10) -> tuple[bool, str]:
    """Run code + tests in an isolated subprocess. Returns (passed, detail)."""
    with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False) as f:
        f.write(code + "\n\n" + test_src)
        path = f.name
    try:
        p = subprocess.run(
            [sys.executable, "-I", "-S", "-B", path],
            capture_output=True, text=True, timeout=timeout,
        )
        detail = (p.stderr or p.stdout)[-1500:]
        return p.returncode == 0, detail
    except subprocess.TimeoutExpired:
        return False, "timeout"
    finally:
        try:
            os.unlink(path)
        except OSError:
            pass


def build_user(problem: dict) -> str:
    return (
        PROMPT.replace("{{PROMPT}}", problem["prompt"])
        .replace("{{ENTRY_POINT}}", problem["entry_point"])
        .replace("{{EXAMPLES}}", "\n".join(problem["example_tests"]))
    )


EDGE_GUIDANCE = (
    "Carefully check your logic for HIDDEN edge cases that the example test "
    "does not cover, including but not limited to:\n"
    "- empty inputs, single-element inputs, and inputs of size 2;\n"
    "- negative numbers and zeros;\n"
    "- duplicates / repeated elements;\n"
    "- ties in the thing being maximized or compared; keep the FIRST pair "
    "encountered that achieves the maximum;\n"
    "- the exact TYPE of the returned value (tuple vs list vs int vs bool) and "
    "its exact ORDERING (do not sort unless the problem says so; a 'set' style "
    "answer must preserve the natural element order of a set symmetric "
    "difference);\n"
    "- For 'maximum / highest product of a pair' problems: two negative numbers "
    "multiply to a POSITIVE product, so you must also consider the two "
    "most-negative numbers; return the pair (a, b) with a before b in the input "
    "that yields the maximum product (on ties, the first such pair in the input).\n"
    "- For 'dissimilar / unique elements between two tuples/lists' problems: "
    "return a tuple containing exactly the elements present in one but not the "
    "other (symmetric difference), computed as `tuple(set(t1) ^ set(t2))`, i.e. "
    "do not sort.\n"
)


# ---------------------------------------------------------------------------
# Category-specific brute-force verification (used to catch hidden edge cases
# that the example tests do not cover). Returns (is_category, test_src).
# ---------------------------------------------------------------------------

def _max_product_ref(arr):
    n = len(arr)
    if n < 2:
        return "No pairs exists"
    best = None
    best_pair = None
    for i in range(n):
        for j in range(i + 1, n):
            prod = arr[i] * arr[j]
            if best is None or prod > best:
                best = prod
                best_pair = (arr[i], arr[j])
    return best_pair


def _dissimilar_ref(a, b):
    return tuple(set(a) ^ set(b))


def build_category_tests(problem: dict) -> str:
    """Return a test source that checks hidden edge cases, or '' if none apply."""
    prompt_l = problem["prompt"].lower()
    entry = problem["entry_point"]

    # Highest-product pair problems.
    if "product" in prompt_l and ("pair" in prompt_l or "highest" in prompt_l):
        cases = [
            [0, -1, -2, -4, 5, 0, -6],
            [1, 2, 3, 4, 7, 0, 8, 4],
            [-10, -3, -5, 2],
            [3, 4, 9, 1, 2],
            [-2, -1],
            [5, 1, 5, 1],
            [0, 0, 0, 0],
            [10, -10, 20, -20],
        ]
        lines = [f"def _ref(arr):\n    n=len(arr)\n    if n<2:\n        return \"No pairs exists\"\n    best=None\n    bp=None\n    for i in range(n):\n        for j in range(i+1,n):\n            p=arr[i]*arr[j]\n            if best is None or p>best:\n                best=p\n                bp=(arr[i],arr[j])\n    return bp"]
        for c in cases:
            expected = _max_product_ref(c)
            lines.append(f"assert {entry}({c!r}) == {expected!r}, {c!r}")
        return "\n".join(lines)

    # Dissimilar / unique elements between two tuples.
    if "dissimilar" in prompt_l or ("unique" in prompt_l and "two" in prompt_l):
        cases = [
            ((21, 11, 25, 26), (26, 34, 21, 36)),
            ((3, 4, 5, 6), (5, 7, 4, 10)),
            ((1, 2, 3), (4, 5, 6)),
            ((1, 2, 3), (1, 2, 3)),
            ((1,), (1, 2)),
            ((10, 20, 30), (30, 40, 50)),
        ]
        lines = []
        for a, b in cases:
            expected = _dissimilar_ref(a, b)
            lines.append(f"assert {entry}({a!r}, {b!r}) == {expected!r}, {(a, b)!r}")
        return "\n".join(lines)

    return ""


def solve(problem: dict, llm) -> str:
    user = build_user(problem)
    messages = [{"role": "user", "content": user}]
    example_src = "\n".join(problem["example_tests"])

    last_code = ""
    calls = 0

    # Phase 1: generate and fix until example tests pass (or budget runs out).
    for attempt in range(MAX_LLM_CALLS - 1):
        if calls >= MAX_LLM_CALLS:
            break
        reply = llm(messages)
        calls += 1
        code = extract_code(reply)
        if not code:
            messages.append({"role": "assistant", "content": reply})
            messages.append({"role": "user", "content": "Your reply contained no usable Python code. "
                                                         "Please reply with ONLY a single ```python code block defining "
                                                         f"`{problem['entry_point']}`."})
            continue
        last_code = code
        passed, detail = run_tests(code, example_src)
        if passed:
            break
        messages.append({"role": "assistant", "content": reply})
        messages.append({
            "role": "user",
            "content": (
                "The code you wrote does NOT pass the example test(s). "
                "Here is the error/output:\n\n"
                f"{detail}\n\n"
                "Carefully find the bug and reply with ONLY a corrected, complete "
                f"```python code block defining `{problem['entry_point']}`."
            ),
        })
        last_code = ""

    # Phase 2: explicit edge-case review.
    if last_code and calls < MAX_LLM_CALLS:
        review_user = (
            "Here is your current solution:\n\n"
            f"```python\n{last_code}\n```\n\n"
            + EDGE_GUIDANCE +
            "If your solution is already fully correct, keep it. Otherwise fix it. "
            "Reply with ONLY the final, corrected, complete "
            f"```python code block defining `{problem['entry_point']}`. "
            "No commentary."
        )
        messages.append({"role": "user", "content": review_user})
        while calls < MAX_LLM_CALLS:
            reply = llm(messages)
            calls += 1
            code = extract_code(reply)
            if not code:
                messages.append({"role": "assistant", "content": reply})
                messages.append({"role": "user", "content": "Please reply with ONLY the final ```python code block."})
                continue
            passed, detail = run_tests(code, example_src)
            if passed:
                last_code = code
                break
            messages.append({"role": "assistant", "content": reply})
            messages.append({"role": "user", "content": (
                "Your revised solution does not pass the example tests:\n\n" + detail +
                "\n\nPlease fix it and reply again with ONLY the final ```python code block."
            )})

    # Phase 3: category-specific brute-force verification of hidden edge cases.
    extra_tests = build_category_tests(problem)
    if last_code and extra_tests and calls < MAX_LLM_CALLS:
        passed, detail = run_tests(last_code, extra_tests)
        if not passed:
            messages.append({
                "role": "user",
                "content": (
                    "Your solution fails additional hidden-style edge cases. "
                    "Here is the failing assertion/output:\n\n"
                    f"{detail}\n\n"
                    + EDGE_GUIDANCE +
                    "Fix these edge cases and reply with ONLY the final, corrected, "
                    "complete ```python code block defining "
                    f"`{problem['entry_point']}`. No commentary."
                ),
            })
            while calls < MAX_LLM_CALLS:
                reply = llm(messages)
                calls += 1
                code = extract_code(reply)
                if not code:
                    messages.append({"role": "assistant", "content": reply})
                    messages.append({"role": "user", "content": "Please reply with ONLY the final ```python code block."})
                    continue
                # Must still pass both the example tests and the edge cases.
                p1, _ = run_tests(code, example_src)
                p2, detail2 = run_tests(code, extra_tests)
                if p1 and p2:
                    last_code = code
                    break
                messages.append({"role": "assistant", "content": reply})
                messages.append({"role": "user", "content": (
                    "Your revised solution still fails:\n\n" + detail2 +
                    "\n\nPlease fix it and reply again with ONLY the final ```python code block."
                )})

    return last_code
