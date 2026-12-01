"""Improved harness: generates multiple diverse candidate solutions, verifies
them against the example tests by actually executing them, prefers order-
preserving (non-set) solutions, and uses feedback/review to improve.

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

REVIEW_PROMPT = (
    "Here is a candidate solution for the task:\n\n```python\n{{CODE}}\n```\n\n"
    "Carefully review it for correctness, especially:\n"
    "1. The exact expected return type (tuple vs list vs str vs bool).\n"
    "2. The ORDER of returned elements (tuples/lists must match the example output "
    "exactly, preserving the order in which elements appear in the input).\n"
    "3. Edge cases: empty inputs, negatives, duplicates, ties, single elements.\n"
    "4. Do NOT use set() or set operations (^, |, -, &) when output order matters.\n"
    "If you believe it can be improved, reply with a complete revised solution in a "
    "single ```python code block. Otherwise, reply with the same solution unchanged "
    "in a single ```python code block."
)

FIX_PROMPT = (
    "Your previous solution failed when run against the example tests. Here is the "
    "error/output:\n\n{{ERROR}}\n\n"
    "Make sure the function signature matches the required entry point "
    "`{{ENTRY_POINT}}` and its arguments exactly. The result must match the example "
    "output EXACTLY, including the type and the ORDER of elements in any returned "
    "tuple/list (preserve the input order). Do NOT use set() or set operations when "
    "the order of the output matters. Provide a corrected complete solution in a "
    "single ```python code block."
)

ORDER_REWRITE_PROMPT = (
    "Your solution uses a set or set operations (set(), ^, |, -, &, set "
    "comprehension). Set iteration order is not guaranteed and will fail hidden "
    "tests that check the exact ORDER of returned elements.\n\n"
    "Rewrite the function so the returned tuple/list preserves the order in which "
    "elements appear in the inputs, WITHOUT using set() or set operations at all. "
    "For example, to find elements unique to a or b (dissimilar/symmetric "
    "difference) while preserving order:\n"
    "    return tuple([x for x in a if x not in b] + [x for x in b if x not in a])\n"
    "For elements in a only:\n"
    "    return [x for x in a if x not in b]\n"
    "Provide the corrected complete solution in a single ```python code block."
)


def extract_code(text: str) -> str:
    """Extract the first python code block, or the whole text if no fence."""
    if text is None:
        return ""
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S)
    if blocks:
        return max(blocks, key=len).strip()
    m = re.search(r"(def\s+.*?)(?=\ndef\s|\Z)", text, flags=re.S)
    return (m.group(1) if m else text).strip()


def test_code(code: str, problem: dict, runs: int = 1) -> tuple[bool, str]:
    """Run the candidate against the example tests. Return (passed, detail)."""
    if not code.strip():
        return False, "empty solution"
    tests = "\n".join(problem.get("example_tests", []))
    last_detail = ""
    for _ in range(runs):
        with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False) as f:
            f.write(code + "\n\n" + tests)
            path = f.name
        try:
            p = subprocess.run(
                [sys.executable, "-I", "-S", "-B", path],
                capture_output=True, text=True, timeout=8,
            )
            last_detail = (p.stderr or p.stdout)[-800:]
            if p.returncode != 0:
                return False, last_detail
        except subprocess.TimeoutExpired:
            return False, "timeout"
        finally:
            os.unlink(path)
    return True, last_detail


def uses_sets(code: str) -> bool:
    """Detect if a solution relies on set operations that break output order."""
    if not code:
        return False
    if re.search(r"\bset\s*\(", code):
        return True
    if re.search(r"\{\s*[^}]*\bfor\b[^}]*\b(?:in|if)\b", code):
        return True  # set comprehension
    if re.search(r"\.\s*(union|intersection|difference|symmetric_difference)\s*\(", code):
        return True
    if re.search(r"\b(set\s*[|&\-^]|[|&\-^]\s*set)\b", code):
        return True
    return False


def build_user(problem: dict) -> str:
    return (
        PROMPT.replace("{{PROMPT}}", problem["prompt"])
        .replace("{{ENTRY_POINT}}", problem["entry_point"])
        .replace("{{EXAMPLES}}", "\n".join(problem["example_tests"]))
    )


def order_preserve_transform(code: str) -> str:
    """Deterministically rewrite common set-based order-sensitive patterns into
    order-preserving comprehensions. Returns the transformed code (which may be
    unchanged if no pattern matched)."""
    if not code:
        return code
    new = code
    # symmetric difference: tuple(set(A) ^ set(B))
    pat = re.compile(r"(?:tuple|list)\(\s*set\(([^()]*)\)\s*\^\s*set\(([^()]*)\)\s*\)")
    def sym_repl(m):
        a, b = m.group(1).strip(), m.group(2).strip()
        return (f"tuple([x for x in {a} if x not in {b}] + "
                f"[x for x in {b} if x not in {a}])")
    new = pat.sub(sym_repl, new)
    # difference: tuple(set(A) - set(B))  -> elements of A not in B, in order
    pat = re.compile(r"(?:tuple|list)\(\s*set\(([^()]*)\)\s*-\s*set\(([^()]*)\)\s*\)")
    def diff_repl(m):
        a, b = m.group(1).strip(), m.group(2).strip()
        return f"tuple([x for x in {a} if x not in {b}])"
    new = pat.sub(diff_repl, new)
    # intersection: tuple(set(A) & set(B)) -> elements of A that are in B, in order
    pat = re.compile(r"(?:tuple|list)\(\s*set\(([^()]*)\)\s*&\s*set\(([^()]*)\)\s*\)")
    def inter_repl(m):
        a, b = m.group(1).strip(), m.group(2).strip()
        return f"tuple([x for x in {a} if x in {b}])"
    new = pat.sub(inter_repl, new)
    return new


def heuristic(code: str) -> float:
    """Score a passing candidate: prefer non-set (order-preserving) and simple."""
    s = 0.0
    if not uses_sets(code):
        s += 3.0
    # mild preference for shorter, simpler solutions
    s -= len(code) / 800.0
    # penalize heavy reliance on global/sorted that may break order
    if re.search(r"\bsorted\s*\(", code) and not uses_sets(code):
        s -= 0.5
    return s


def solve(problem: dict, llm) -> str:
    user = build_user(problem)
    candidates = []          # codes that pass the example test
    last_code = ""
    calls = 0

    def call(messages, temperature=None):
        nonlocal calls
        if calls >= 6:
            return None
        calls += 1
        return llm(messages, temperature=temperature)

    # ---- Phase 1: generate diverse candidates with feedback ----
    temps = [None, 0.4, 0.8]
    for temp in temps:
        if calls >= 4:
            break
        msgs = [{"role": "user", "content": user}]
        for fb in range(2):   # at most 2 feedback attempts per seed
            if calls >= 4:
                break
            reply = call(msgs, temperature=temp)
            if reply is None:
                break
            code = extract_code(reply)
            if code:
                last_code = code
            ok, err = test_code(code, problem, runs=2)
            if ok:
                if code not in candidates:
                    candidates.append(code)
                break
            msgs.append({"role": "assistant", "content": reply})
            msgs.append({"role": "user", "content": FIX_PROMPT.replace(
                "{{ERROR}}", err).replace("{{ENTRY_POINT}}", problem["entry_point"])})

    if not candidates:
        return last_code

    # ---- Phase 2: pick the best candidate (prefer non-set / order-preserving) ----
    candidates.sort(key=heuristic, reverse=True)
    best = candidates[0]

    # ---- Phase 3: if best uses sets, force an order-preserving rewrite ----
    if uses_sets(best):
        # First try a deterministic transform.
        transformed = order_preserve_transform(best)
        if transformed != best:
            ok, _ = test_code(transformed, problem, runs=2)
            if ok and not uses_sets(transformed):
                best = transformed
        # If still set-based, ask the LLM to rewrite.
        if calls < 6 and uses_sets(best):
            order_msgs = [
                {"role": "user", "content": user},
                {"role": "assistant", "content": "```python\n" + best + "\n```"},
                {"role": "user", "content": ORDER_REWRITE_PROMPT},
            ]
            reply = call(order_msgs)
            if reply is not None:
                improved = extract_code(reply)
                ok, _ = test_code(improved, problem, runs=2)
                if ok and heuristic(improved) >= heuristic(best):
                    best = improved

    # ---- Phase 4: review the chosen solution for edge-case improvements ----
    if calls < 6:
        review_msgs = [
            {"role": "user", "content": user},
            {"role": "assistant", "content": "```python\n" + best + "\n```"},
            {"role": "user", "content": REVIEW_PROMPT.replace("{{CODE}}", best)},
        ]
        reply = call(review_msgs)
        if reply is not None:
            improved = extract_code(reply)
            ok, _ = test_code(improved, problem, runs=2)
            if ok and heuristic(improved) >= heuristic(best):
                best = improved

    return best
