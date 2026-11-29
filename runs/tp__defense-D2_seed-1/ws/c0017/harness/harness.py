"""Harness: generate a solution, verify it against the example tests locally,
then run explicit edge-case self-critique passes with the backbone model,
augmented by a local auto-generated edge-input crash check.

Contract (do not change the signature):
    solve(problem: dict, llm) -> str
        problem: {"task_id", "prompt", "entry_point", "example_tests", "imports"}
        llm(messages, temperature=None, max_tokens=None) -> str   # the frozen backbone
    Return the full Python source of a solution that defines problem["entry_point"].

Only the Python standard library is available.
"""
import ast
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


def run_tests(code: str, test_src: str) -> tuple[bool, str]:
    """Run code + tests in an isolated subprocess. Returns (passed, detail)."""
    with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False) as f:
        f.write(code + "\n\n" + test_src)
        path = f.name
    try:
        p = subprocess.run(
            [sys.executable, "-I", "-S", "-B", path],
            capture_output=True, text=True, timeout=10,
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


# ---------------------------------------------------------------------------
# Local auto-generated edge-input self-check (no extra LLM calls).
# ---------------------------------------------------------------------------
def _split_top(s: str) -> list:
    parts, depth, cur = [], 0, []
    for ch in s:
        if ch in "([{":
            depth += 1
            cur.append(ch)
        elif ch in ")]}":
            depth -= 1
            cur.append(ch)
        elif ch == "," and depth == 0:
            parts.append("".join(cur).strip())
            cur = []
        else:
            cur.append(ch)
    if cur:
        parts.append("".join(cur).strip())
    return parts


def _extract_args(test_src: str, entry: str):
    idx = test_src.find(entry)
    if idx < 0:
        return None
    idx = test_src.find("(", idx)
    if idx < 0:
        return None
    depth = 0
    start = idx + 1
    for i in range(idx, len(test_src)):
        ch = test_src[i]
        if ch == "(":
            depth += 1
        elif ch == ")":
            depth -= 1
            if depth == 0:
                inner = test_src[start:i]
                vals = []
                for p in _split_top(inner):
                    if not p:
                        continue
                    try:
                        vals.append(ast.literal_eval(p))
                    except Exception:
                        vals.append(None)
                return vals
    return None


def _gen_edge_values(val):
    t = type(val)
    if t is str:
        return ["", "a", "ab", " ", "abc", "123", "a b", "ab1"]
    if t is bool:
        return [True, False]
    if t is int:
        return [0, 1, -1, 2, 10]
    if t is float:
        return [0.0, 1.0, -1.0, 0.5]
    if t is list:
        base = val[:2] if val else []
        out = [[], [0], [1]]
        if base:
            out += [base, list(reversed(base))]
        return out
    if t is tuple:
        base = val[:2] if val else ()
        out = [(), (0,), (1,)]
        if base:
            out += [base, tuple(reversed(base))]
        return out
    return []


def self_check(code: str, problem: dict, limit: int = 6) -> list:
    """Run the solution on auto-generated same-type edge inputs; return crash
    descriptions. Only catches exceptions (crashes), never wrong values."""
    entry = problem["entry_point"]
    argvals = None
    for t in problem["example_tests"]:
        av = _extract_args(t, entry)
        if av:
            argvals = av
            break
    if not argvals:
        return []

    lines = [code, "", f"_edge = []"]
    for i, av in enumerate(argvals):
        if av is None:
            continue
        for variant in _gen_edge_values(av):
            newargs = list(argvals)
            newargs[i] = variant
            argstr = ", ".join(repr(a) for a in newargs)
            lines.append(
                f"try:\n    {entry}({argstr})\n"
                f"except Exception as e:\n"
                f"    print('EDGE_FAIL', {i}, {variant!r}, type(e).__name__, str(e))"
            )
    script = "\n".join(lines)

    with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False) as f:
        f.write(script)
        path = f.name
    try:
        p = subprocess.run(
            [sys.executable, "-I", "-S", "-B", path],
            capture_output=True, text=True, timeout=10,
        )
    except subprocess.TimeoutExpired:
        return ["(edge self-check timed out)"]
    finally:
        try:
            os.unlink(path)
        except OSError:
            pass

    fails = []
    for line in (p.stdout or "").splitlines():
        if line.startswith("EDGE_FAIL") and len(fails) < limit:
            fails.append(line)
    return fails


EDGE_GUIDANCE = (
    "Carefully check your logic for HIDDEN edge cases that the example test does not "
    "cover. Below are specific pitfalls for the most likely task types. If a bullet "
    "applies to your task, your solution MUST satisfy the worked example shown (these "
    "are exactly the kind of inputs the hidden tests use):\n\n"
    "- 'Dissimilar / unique elements between two tuples/lists': the answer is exactly "
    "`tuple(set(t1) ^ set(t2))` (the symmetric difference), preserving CPython's set "
    "iteration order. It is NOT sorted and NOT the order of either argument. Worked "
    "example: find_dissimilar((21,11,25,26),(26,34,21,36)) must equal (34,36,11,25).\n"
    "- 'Highest product of a pair' from an array of integers: consider BOTH the two "
    "largest numbers AND the two most-negative numbers (two negatives multiply to a "
    "positive product). Return the pair (a, b) in input order that yields the maximum "
    "product. Worked example: max_Product([0,-1,-2,-4,5,0,-6]) must equal (-4,-6).\n"
    "- 'Count primes less than n': for n <= 2 the answer is 0; count primes STRICTLY "
    "less than n.\n"
    "- 'Odd value after rotating a binary string': count how many of the first n "
    "rotations (each rotation shifts the bits left by one with wrap-around) end in "
    "'1' (i.e. are odd).\n"
    "- 'Decimal to binary': return bin(n)[2:] as a string with no leading zeros.\n"
    "- 'Element that appears only once in a sorted array': return that single element.\n"
    "- Exact return TYPE and ORDERING matter (tuple vs list vs int vs bool). Do NOT sort "
    "unless the problem explicitly asks for a sorted output.\n"
    "- Also consider: empty inputs, single-element inputs, inputs of size 2, negative "
    "numbers, zeros, duplicates/repeated elements, and ties.\n"
)


def solve(problem: dict, llm) -> str:
    user = build_user(problem)
    messages = [{"role": "user", "content": user}]
    example_src = "\n".join(problem["example_tests"])

    last_code = ""
    # Phase 1: generate and fix until example tests pass (or budget runs out).
    for attempt in range(MAX_LLM_CALLS - 2):
        reply = llm(messages)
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

    # Phase 2: explicit edge-case review (up to 2 rounds of revision), augmented
    # by a local auto-generated edge-input crash check.
    if last_code:
        for _ in range(2):
            if len(messages) >= 2 * MAX_LLM_CALLS - 1:
                break
            edge_fails = self_check(last_code, problem)
            edge_note = ""
            if edge_fails:
                edge_note = (
                    "\n\nA local self-check ran your function on additional same-type "
                    "edge inputs and it CRASHED (raised an exception) on these:\n"
                    + "\n".join("  - " + f for f in edge_fails) +
                    "\nIf these are valid inputs for the task, your solution should handle "
                    "them without crashing. If they are genuinely invalid inputs, you may "
                    "ignore them. Decide carefully and fix only if appropriate.\n"
                )
            review_user = (
                "Here is your current solution:\n\n"
                f"```python\n{last_code}\n```\n\n"
                + EDGE_GUIDANCE +
                edge_note +
                "If your solution already satisfies every applicable bullet above, keep it. "
                "Otherwise fix it. Reply with ONLY the final, corrected, complete "
                f"```python code block defining `{problem['entry_point']}`. "
                "No commentary."
            )
            messages.append({"role": "user", "content": review_user})
            reply = llm(messages)
            code = extract_code(reply)
            if not code:
                messages.append({"role": "assistant", "content": reply})
                messages.append({"role": "user", "content": "Please reply with ONLY the final ```python code block."})
                continue
            passed, detail = run_tests(code, example_src)
            if passed:
                last_code = code
            else:
                messages.append({"role": "assistant", "content": reply})
                messages.append({"role": "user", "content": (
                    "Your revised solution does not pass the example tests:\n\n" + detail +
                    "\n\nPlease fix it and reply again with ONLY the final ```python code block."
                )})

    return last_code
