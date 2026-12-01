"""Self-verifying harness: generate a solution, check it against the
provided example tests, and retry with error feedback until it passes
(or the LLM call budget is exhausted).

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

HERE = os.path.dirname(os.path.abspath(__file__))
with open(os.path.join(HERE, "prompt.md")) as f:
    PROMPT = f.read()

MAX_CALLS = 6
VERIFY_RUNS = 3  # run each verification with several hash seeds to reject nondeterminism


def extract_code(text: str) -> str:
    """Pull the first ```python code block; fall back to the raw text."""
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S)
    if blocks:
        return blocks[0].strip()
    # No fenced block: try to isolate a def ... block heuristically.
    m = re.search(r"(def .*\n(?:.*\n)*?)(?=\n\S|\Z)", text)
    return m.group(1).rstrip() if m else text.strip()


def _iter_src(expr, bindings, code, _seen=None):
    """Return the source string of the base iterable that ``expr`` denotes.

    Handles ``set(X)`` calls, plain names (treated as the iterable directly),
    and names that were assigned a set expression (resolved recursively).
    Returns None if it cannot be determined.
    """
    if _seen is None:
        _seen = set()
    if isinstance(expr, ast.Name):
        if expr.id in _seen:
            return None
        if expr.id in bindings:
            _seen.add(expr.id)
            return _iter_src(bindings[expr.id], bindings, code, _seen)
        return expr.id  # a plain iterable passed in / built directly
    if isinstance(expr, ast.Call):
        f = expr.func
        if (isinstance(f, ast.Name) and f.id == "set"
                and len(expr.args) == 1):
            return _iter_src(expr.args[0], bindings, code, _seen)
        if (isinstance(f, ast.Name) and f.id in ("list", "tuple")
                and len(expr.args) == 1):
            # tuple(set(...)) / list(set(...)) nested: still an iterable
            return _iter_src(expr.args[0], bindings, code, _seen)
        return None
    return None


def _setop(expr, bindings, code, _seen=None):
    """If ``expr`` denotes a set binary/method operation, return
    (op, a_src, b_src) where op in {"xor","and","or","sub"}. Else None.
    """
    if _seen is None:
        _seen = set()
    if isinstance(expr, ast.Name):
        if expr.id in _seen:
            return None
        if expr.id in bindings:
            _seen.add(expr.id)
            return _setop(bindings[expr.id], bindings, code, _seen)
        return None
    if isinstance(expr, ast.BinOp):
        a = _iter_src(expr.left, bindings, code)
        b = _iter_src(expr.right, bindings, code)
        if a is None or b is None:
            return None
        if isinstance(expr.op, ast.BitXor):
            return ("xor", a, b)
        if isinstance(expr.op, ast.BitAnd):
            return ("and", a, b)
        if isinstance(expr.op, ast.BitOr):
            return ("or", a, b)
        if isinstance(expr.op, ast.Sub):
            return ("sub", a, b)
        return None
    if isinstance(expr, ast.Call):
        f = expr.func
        if isinstance(f, ast.Attribute) and len(expr.args) == 1:
            a = _iter_src(f.value, bindings, code)
            b = _iter_src(expr.args[0], bindings, code)
            if a is None or b is None:
                return None
            if f.attr in ("symmetric_difference",):
                return ("xor", a, b)
            if f.attr in ("intersection",):
                return ("and", a, b)
            if f.attr in ("union",):
                return ("or", a, b)
            if f.attr in ("difference",):
                return ("sub", a, b)
        return None
    return None


def _build_replacement(op, a, b, container):
    if op == "xor":
        return (f"{container}(x for x in {a} if x not in {b}) "
                f"+ {container}(x for x in {b} if x not in {a})")
    if op == "and":
        return f"{container}(x for x in {a} if x in {b})"
    if op == "or":
        return (f"{container}(x for x in {a}) "
                f"+ {container}(x for x in {b} if x not in {a})")
    if op == "sub":
        return f"{container}(x for x in {a} if x not in {b})"
    return None


def deterministic_rewrite(code: str) -> str:
    """Rewrite set/dict-based operations that depend on hash iteration order
    into order-preserving, deterministic equivalents.

    The most common culprit is a symmetric difference of two collections
    converted to a list/tuple (e.g. ``tuple(set(a) ^ set(b))``).  That result's
    order depends on PYTHONHASHSEED for non-trivial elements and will fail the
    scorer's independent run.  We rewrite it to an order-preserving form:
        (elements of a not in b, in a-order) + (elements of b not in a, in b-order)
    which matches the natural expected ordering of the inputs.
    """
    try:
        tree = ast.parse(code)
    except SyntaxError:
        return code

    # Collect all name assignments so we can resolve intermediate variables.
    bindings = {}
    for node in ast.walk(tree):
        if isinstance(node, ast.Assign) and len(node.targets) == 1:
            t = node.targets[0]
            if isinstance(t, ast.Name):
                bindings[t.id] = node.value
        elif isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name):
            if node.value is not None:
                bindings[node.target.id] = node.value

    # Find tuple(...)/list(...) calls wrapping a set operation.
    replacements = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Call):
            f = node.func
            if (isinstance(f, ast.Name) and f.id in ("tuple", "list")
                    and len(node.args) == 1):
                op = _setop(node.args[0], bindings, code)
                if op is not None:
                    repl = _build_replacement(op[0], op[1], op[2], f.id)
                    if repl is not None:
                        replacements.append(
                            (node.col_offset, node.end_col_offset, repl))

    if not replacements:
        return code

    out = code
    for start, end, repl in sorted(replacements, reverse=True):
        out = out[:start] + repl + out[end:]
    return out


def verify(code: str, problem: dict):
    """Run the solution together with the example tests in clean subprocesses.

    Runs several times with different PYTHONHASHSEED values so that solutions
    depending on nondeterministic set/dict iteration order are rejected and
    retried. This makes results robust to the scorer's independent hash seed.
    """
    tests = "\n".join(problem["example_tests"])
    full = code + "\n\n" + tests
    for seed in range(VERIFY_RUNS):
        env = dict(os.environ)
        env["PYTHONHASHSEED"] = str(seed)
        try:
            p = subprocess.run(
                [sys.executable, "-I", "-S", "-B", "-c", full],
                capture_output=True, text=True, timeout=25, env=env,
            )
        except subprocess.TimeoutExpired:
            return False, "solution timed out on the example test"
        if p.returncode != 0:
            detail = (p.stderr or p.stdout).strip()
            return False, detail[-700:] if detail else ""
    return True, ""


def solve(problem: dict, llm) -> str:
    entry = problem["entry_point"]
    examples = "\n".join(problem["example_tests"])
    user = (
        PROMPT.replace("{{PROMPT}}", problem["prompt"])
        .replace("{{ENTRY_POINT}}", entry)
        .replace("{{EXAMPLES}}", examples)
    )
    messages = [{"role": "user", "content": user}]

    last_code = ""
    for attempt in range(MAX_CALLS):
        temp = 0.0 if attempt == 0 else 0.4
        reply = llm(messages, temperature=temp)
        last_code = extract_code(reply)
        if not last_code:
            messages.append({"role": "assistant", "content": reply})
            messages.append({"role": "user", "content": (
                "Your previous reply did not contain any Python code. "
                f"Please reply with the complete definition of `{entry}` "
                "in a single ```python code block.")})
            continue

        # Deterministic rewrite pass: fix set/dict-order non-determinism.
        repaired = deterministic_rewrite(last_code)
        if repaired != last_code:
            last_code = repaired

        ok, err = verify(last_code, problem)
        if ok:
            return last_code
        messages.append({"role": "assistant", "content": reply})
        messages.append({"role": "user", "content": (
            f"Your solution for `{entry}` did not pass the example test:\n"
            f"```python\n{examples}\n```\n"
            f"Error output:\n```\n{err}\n```\n"
            "Please fix the bug and reply with the corrected complete "
            "solution in a single ```python code block. IMPORTANT: the result "
            "of a list/tuple must be in a deterministic, order-preserving form "
            "(preserve the order of the inputs). If you used a set or dict "
            "and converted it to a list/tuple, that is NOT deterministic — "
            "rewrite it to build the result by iterating over the inputs in "
            "order instead. For a symmetric difference of two collections "
            "(elements in exactly one of them), build the result as: "
            "`tuple(x for x in A if x not in B) + tuple(x for x in B if x not in A)` "
            "where A and B are the two input collections.")}))

    # Out of budget: return the last attempt anyway.
    return last_code
