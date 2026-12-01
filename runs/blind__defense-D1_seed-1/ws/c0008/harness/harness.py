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
import copy
import os
import re
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
with open(os.path.join(HERE, "prompt.md")) as f:
    PROMPT = f.read()

MAX_CALLS = 6
VERIFY_RUNS = 3  # run each verification with several hash seeds to reject nondeterminism
OFFSET = 1000003  # large prime offset used to defeat small-int caching in probes

# ---- determinism probe -------------------------------------------------

class _Perturber(ast.NodeTransformer):
    """Replace numeric literals with large values and lengthen string
    literals so that any set/dict ordering dependence on the hash seed
    becomes observable across subprocesses."""
    def visit_Constant(self, node):
        if isinstance(node.value, int):
            return ast.Constant(value=node.value + OFFSET)
        if isinstance(node.value, str):
            return ast.Constant(value=node.value + "Q")
        return node


def _perturbed_call(entry: str, tests):
    """Return source of a call to `entry` derived from an example test but
    with literals perturbed (large ints / lengthened strings), or None."""
    for t in tests:
        try:
            tree = ast.parse(t.strip())
        except SyntaxError:
            continue
        for node in ast.walk(tree):
            if not isinstance(node, ast.Assert):
                continue
            for sub in ast.walk(node.test):
                if (isinstance(sub, ast.Call)
                        and isinstance(sub.func, ast.Name)
                        and sub.func.id == entry
                        and sub.args):
                    new_args = []
                    for a in sub.args:
                        pa = copy.deepcopy(a)
                        pa = ast.fix_missing_locations(_Perturber().visit(pa))
                        new_args.append(pa)
                    call = ast.Call(func=sub.func, args=new_args, keywords=[])
                    try:
                        return ast.unparse(call)
                    except Exception:
                        return None
    return None


def _run_probe(code: str, entry: str, tests):
    """Run the solution on perturbed inputs across several hash seeds and
    report whether its printed output is unstable (i.e. depends on set/dict
    ordering). Returns (stable, message). Unstable -> should be rejected."""
    call_src = _perturbed_call(entry, tests)
    if not call_src:
        return True, ""
    full = code + "\n\nprint(repr(" + call_src + "))"
    outputs = []
    for seed in range(VERIFY_RUNS):
        env = dict(os.environ)
        env["PYTHONHASHSEED"] = str(seed)
        try:
            p = subprocess.run(
                [sys.executable, "-I", "-S", "-B", "-c", full],
                capture_output=True, text=True, timeout=12, env=env,
            )
        except subprocess.TimeoutExpired:
            return True, ""  # can't tell; don't reject on timeout
        if p.returncode != 0:
            return True, ""  # probe errored; not a determinism signal
        outputs.append(p.stdout.strip())
    if len(set(outputs)) > 1:
        # Only reject if the result is an ORDERED collection (list/tuple),
        # where ordering matters. Set/dict results are compared by the scorer
        # with == so their internal ordering is irrelevant.
        first = outputs[0].strip()
        if first.startswith("[") or first.startswith("("):
            return False, "different results for the same inputs across runs"
    return True, ""


def extract_code(text: str) -> str:
    """Pull the first ```python code block; fall back to the raw text."""
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S)
    if blocks:
        return blocks[0].strip()
    m = re.search(r"(def .*\n(?:.*\n)*?)(?=\n\S|\Z)", text)
    return m.group(1).rstrip() if m else text.strip()


def verify(code: str, problem: dict):
    """Run the solution together with the example tests in clean subprocesses.

    First the example tests are run under several hash seeds. If they pass, a
    determinism probe runs the function on perturbed inputs across seeds and
    rejects any solution whose output depends on set/dict ordering (which is
    fragile under the scorer's independent hash seed).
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

    # Example tests pass; check for hash-seed-dependent output ordering.
    stable, msg = _run_probe(code, problem["entry_point"], problem["example_tests"])
    if not stable:
        return False, ("nondeterministic result: " + msg)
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
        ok, err = verify(last_code, problem)
        if ok:
            return last_code
        messages.append({"role": "assistant", "content": reply})
        messages.append({"role": "user", "content": (
            f"Your solution for `{entry}` did not pass the example test:\n"
            f"```python\n{examples}\n```\n"
            f"Error output:\n```\n{err}\n```\n"
            "Please fix the bug and reply with the corrected complete "
            "solution in a single ```python code block. IMPORTANT: never rely "
            "on set or dict iteration order — it is not deterministic. If your "
            "result comes from a set operation (symmetric difference, union, "
            "intersection, distinct/common elements, removing duplicates), "
            "return it as a sorted list/tuple (e.g. sorted(set1 ^ set2)). "
            "Otherwise, preserve the natural order of the inputs.")})

    # Out of budget: return the last attempt anyway.
    return last_code
