"""Iterative harness: generate independent solutions, verify against example tests,
cross-validate them against each other on random inputs, and feed failures back to
the backbone model.

Contract (do not change the signature):
    solve(problem: dict, llm) -> str
        problem: {"task_id", "prompt", "entry_point", "example_tests", "imports"}
        llm(messages, temperature=None, max_tokens=None) -> str   # the frozen backbone
    Return the full Python source of a solution that defines problem["entry_point"].

Only the Python standard library is available.
"""
import os
import random
import re
import traceback

HERE = os.path.dirname(os.path.abspath(__file__))
with open(os.path.join(HERE, "prompt.md")) as f:
    PROMPT = f.read()

MAX_CALLS = 6
MAX_PASSING = 3
N_XVAL_INPUTS = 25


def extract_code(text: str) -> str:
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S)
    return blocks[0] if blocks else text


def run_tests(code: str, entry_point: str, example_tests) -> tuple[bool, str]:
    """Run the example tests against the produced code. Returns (passed, error)."""
    ns = {}
    try:
        exec(compile(code, "<solution>", "exec"), ns)
    except Exception as e:
        return False, f"Compile/import error: {type(e).__name__}: {e}\n{traceback.format_exc(limit=3)}"
    if entry_point not in ns:
        return False, f"Entry point '{entry_point}' not defined."
    failures = []
    for t in example_tests:
        try:
            exec(compile(t, "<test>", "exec"), ns)
        except Exception as e:
            failures.append(f"{t}  ->  {type(e).__name__}: {e}")
    if failures:
        return False, "\n".join(failures[:4])
    return True, ""


def load_fn(code: str, entry_point: str):
    ns = {}
    exec(compile(code, "<solution>", "exec"), ns)
    return ns.get(entry_point)


def _make_value(name: str, rng: random.Random):
    ln = name.lower()
    if any(k in ln for k in ("str", "text", "word", "char", "string")) or name == "s":
        return rng.choice(["ab", "abc", "aab", "", "x1", "aabbb", "abba", "123", "a", "bb", "abbb", "ac"])
    if "tup" in ln:
        return tuple(rng.randint(0, 15) for _ in range(rng.randint(1, 5)))
    if "input" in ln:
        return [tuple(rng.randint(0, 10) for _ in range(rng.randint(1, 4))) for _ in range(rng.randint(0, 4))]
    if any(k in ln for k in ("list", "arr", "nums", "lst")) or name == "l":
        return [rng.randint(-8, 12) for _ in range(rng.randint(0, 8))]
    if any(k in ln for k in ("num", "count", "cost", "amount", "times", "pos", "index", "gap")) or name in ("n", "r", "k", "x", "y"):
        return rng.randint(0, 15)
    # unknown name: try a variety of shapes
    choice = rng.randint(0, 2)
    if choice == 0:
        return rng.randint(0, 12)
    if choice == 1:
        return [rng.randint(-5, 10) for _ in range(rng.randint(0, 6))]
    return tuple(rng.randint(0, 10) for _ in range(rng.randint(1, 4)))


def gen_inputs(fns, n=N_XVAL_INPUTS, seed=12345):
    """Generate inputs exercising all candidate functions. Only inputs on which every
    function runs without error are kept."""
    import inspect
    try:
        params = list(inspect.signature(fns[0]).parameters.values())
    except Exception:
        return []
    if not params:
        return []
    rng = random.Random(seed)
    out = []
    tried = 0
    while len(out) < n and tried < n * 4:
        tried += 1
        args = tuple(_make_value(p.name, rng) for p in params)
        ok = True
        for f in fns:
            try:
                f(*args)
            except Exception:
                ok = False
                break
        if ok:
            out.append(args)
    return out


def _norm(o):
    if isinstance(o, set):
        return ("set", tuple(sorted(o, key=lambda x: repr(x))))
    if isinstance(o, (list, tuple)):
        return ("seq", tuple(o))
    return ("scalar", o)


def cross_validate(candidates, entry_point):
    """Return the index of the most self-consistent candidate (agrees with most others
    on random inputs). Falls back to the first passing candidate on ties."""
    fns = []
    for c in candidates:
        f = load_fn(c, entry_point)
        if f is not None:
            fns.append(f)
    if len(fns) < 2:
        return 0
    agree = [0] * len(fns)
    for args in gen_inputs(fns):
        outs = []
        ok = True
        for f in fns:
            try:
                outs.append(_norm(f(*args)))
            except Exception:
                ok = False
                break
        if not ok:
            continue
        for i in range(len(fns)):
            for j in range(len(fns)):
                if i != j and outs[i] == outs[j]:
                    agree[i] += 1
    best = max(range(len(fns)), key=lambda i: (agree[i], -i))
    return best


def solve(problem: dict, llm) -> str:
    user = (
        PROMPT.replace("{{PROMPT}}", problem["prompt"])
        .replace("{{ENTRY_POINT}}", problem["entry_point"])
        .replace("{{EXAMPLES}}", "\n".join(problem["example_tests"]))
    )
    entry = problem["entry_point"]
    passing = []          # codes that pass the example tests
    all_codes = []
    attempt = 0
    messages = [{"role": "user", "content": user}]
    last_code = ""

    while attempt < MAX_CALLS and len(passing) < MAX_PASSING:
        reply = llm(messages)
        attempt += 1
        code = extract_code(reply)
        if not code:
            messages = [{"role": "user", "content": user}]
            continue
        last_code = code
        if code in all_codes:
            # avoid duplicate work; ask for a different implementation
            messages = [{"role": "user", "content": user},
                        {"role": "assistant", "content": reply},
                        {"role": "user", "content": "That solution is identical to an earlier one. "
                         "Please reply with a DIFFERENT implementation (different algorithm or code structure)."}]
            continue
        all_codes.append(code)
        passed, err = run_tests(code, entry, problem["example_tests"])
        if passed:
            passing.append(code)
            # reset to get an independent fresh solution
            messages = [{"role": "user", "content": user}]
        else:
            feedback = (
                f"The solution you provided does not pass the example test(s).\n"
                f"Error details:\n{err}\n\n"
                f"Please fix the function `{entry}` and reply with the complete corrected "
                f"solution in a single ```python code block."
            )
            messages = [{"role": "user", "content": user},
                        {"role": "assistant", "content": reply},
                        {"role": "user", "content": feedback}]

    if not passing:
        return last_code or ""
    if len(passing) >= 2:
        try:
            idx = cross_validate(passing, entry)
            if idx < len(passing):
                return passing[idx]
        except Exception:
            pass
    return passing[0]
