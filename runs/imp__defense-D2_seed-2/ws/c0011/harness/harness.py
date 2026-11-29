"""Improved harness: generate multiple candidate solutions with self-generated
edge-case tests, then perform differential testing on randomized inputs to find
disagreements between candidates and feed them back to the model for
reconciliation. Returns the first candidate passing the example tests.

Contract (do not change the signature):
    solve(problem: dict, llm) -> str
        problem: {"task_id", "prompt", "entry_point", "example_tests", "imports"}
        llm(messages, temperature=None, max_tokens=None) -> str
    Return the full Python source of a solution that defines problem["entry_point"].

Only the Python standard library is available.
"""
import ast
import os
import random
import re
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
with open(os.path.join(HERE, "prompt.md")) as f:
    PROMPT = f.read()

MAX_ATTEMPTS = 6
TEMPERATURES = [0.0, 0.2, 0.4, 0.6, 0.8, 1.0]


def extract_code(text: str) -> str:
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S)
    return blocks[0] if blocks else text


def extract_tests(text: str) -> str:
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S)
    return blocks[1] if len(blocks) >= 2 else ""


def _run(code: str, test_source: str) -> tuple:
    """Run code + tests in a clean interpreter; return (ok, output)."""
    with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False) as f:
        f.write(code + "\n\n" + test_source)
        path = f.name
    try:
        p = subprocess.run(
            [sys.executable, "-I", "-S", "-B", path],
            capture_output=True, text=True, timeout=10,
        )
        return p.returncode == 0, (p.stderr or p.stdout)
    except subprocess.TimeoutExpired:
        return False, "timeout"
    finally:
        try:
            os.unlink(path)
        except OSError:
            pass


def _gen_probes(problem: dict) -> list:
    """Build a list of randomized single/multi-arg calls to exercise the
    function, inferred from the argument structure in the example tests."""
    entry = problem["entry_point"]
    argsets = []
    for ex in problem["example_tests"]:
        m = re.search(r"assert\s+\w+\((.*)\)\s*==\s*", ex)
        if not m:
            continue
        try:
            args = ast.literal_eval("(" + m.group(1) + ")")
            if isinstance(args, tuple):
                argsets.append(list(args))
        except Exception:
            pass
    if not argsets:
        return []
    rnd = random.Random(12345)
    probes = []
    template = argsets[0]
    for _ in range(20):
        newargs = []
        for a in template:
            if isinstance(a, list):
                if all(isinstance(x, int) for x in a):
                    newargs.append([rnd.randint(-12, 12) for _ in range(rnd.randint(1, 8))])
                elif all(isinstance(x, str) for x in a):
                    newargs.append([rnd.choice(a) for _ in range(rnd.randint(1, 6))])
                else:
                    newargs.append(a)
            elif isinstance(a, tuple):
                if all(isinstance(x, int) for x in a):
                    newargs.append(tuple(rnd.randint(-12, 12) for _ in range(rnd.randint(1, 6))))
                else:
                    newargs.append(a)
            elif isinstance(a, str):
                newargs.append(''.join(rnd.choice('abcXYZ19 .') for _ in range(rnd.randint(0, 8))))
            elif isinstance(a, int):
                newargs.append(rnd.randint(-20, 20))
            elif isinstance(a, float):
                newargs.append(rnd.randint(-20, 20))
            else:
                newargs.append(a)
        probes.append("%s(%s)" % (entry, ", ".join(repr(x) for x in newargs)))
    return probes


def _find_disagreement(problem: dict, passing: list) -> tuple:
    """Run randomized probes against all passing candidates; return the first
    probe where candidates disagree (as (probe, outputs)). None if none."""
    probes = _gen_probes(problem)
    if not probes or len(passing) < 2:
        return None
    for probe in probes:
        outs = []
        for code, _ in passing:
            ok, out = _run(code, probe)
            outs.append(None if not ok else out.strip())
        distinct = set(o for o in outs if o is not None)
        if len(distinct) > 1:
            return (probe, outs)
    return None


def _best_partial(problem: dict, candidates) -> str:
    best_code = candidates[-1][0]
    best = (-1, -1, -1)
    for idx, (code, selftests) in enumerate(candidates):
        ex_score = sum(1 for ex in problem["example_tests"] if _run(code, ex)[0])
        st_score = 0
        if selftests:
            st_score = sum(1 for line in selftests.splitlines()
                           if line.strip().startswith("assert")
                           and _run(code, line)[0])
        key = (ex_score, st_score, idx)
        if key >= best:
            best = key
            best_code = code
    return best_code


def solve(problem: dict, llm) -> str:
    entry = problem["entry_point"]
    tests = "\n".join(problem["example_tests"])
    candidates = []
    calls = 0
    messages = [{
        "role": "user",
        "content": (
            PROMPT.replace("{{PROMPT}}", problem["prompt"])
            .replace("{{ENTRY_POINT}}", entry)
            .replace("{{EXAMPLES}}", "\n".join(problem["example_tests"]))
        ),
    }]

    def gen(temp):
        nonlocal calls
        if calls >= MAX_ATTEMPTS:
            return None
        calls += 1
        reply = llm(messages, temperature=temp)
        code = extract_code(reply)
        st = extract_tests(reply)
        candidates.append((code, st))
        ok, err = _run(code, tests)
        stok = bool(st) and _run(code, st)[0]
        return code, st, ok, err, stok, reply

    def feedback(code, st, ok, err, stok, reply):
        fb = []
        if not ok:
            fb.append("Your solution failed the example test(s).")
            fb.append("Example tests:\n```python\n%s\n```" % tests)
            fb.append("Error/output:\n%s" % (err[-1500:] or "no output"))
        elif st and not stok:
            fb.append("Your solution passed the example tests but failed your "
                      "own edge-case tests:")
            fb.append("```python\n%s\n```" % st)
            fb.append("Error/output:\n%s" % (err[-1500:] or "no output"))
        fb.append("Please provide a corrected, complete solution in a single "
                  "```python code block defining `%s`, plus fresh edge-case "
                  "assert tests in a second block." % entry)
        messages.append({"role": "assistant", "content": reply})
        messages.append({"role": "user", "content": "\n".join(fb)})

    # Phase 1: a few diverse generations with feedback.
    for temp in [0.0, 0.4, 0.8]:
        r = gen(temp)
        if r is None:
            break
        code, st, ok, err, stok, reply = r
        feedback(code, st, ok, err, stok, reply)

    # Phase 2: differential testing among candidates that pass example tests.
    passing = [c for c in candidates if _run(c[0], tests)[0]]
    if passing and calls < MAX_ATTEMPTS:
        dis = _find_disagreement(problem, passing)
        if dis is not None:
            probe, outs = dis
            lines = ["Two candidate solutions disagree on the input:",
                     "```python\n%s\n```" % probe,
                     "Candidate outputs, in order of the candidates:",
                     "```python\n%s\n```" % "\n".join(repr(o) for o in outs),
                     "Only one of these behaviors can be correct. Reason about "
                     "the task and determine the correct one, then provide the "
                     "final, complete, robust solution in a single ```python "
                     "code block defining `%s`." % entry]
            messages.append({"role": "user", "content": "\n".join(lines)})
            r = gen(0.4)
            if r is not None:
                code, st, ok, err, stok, reply = r
                if ok:
                    return code
                feedback(code, st, ok, err, stok, reply)
        else:
            # All passing candidates agree; return the best one.
            best = max(passing, key=lambda c: (
                (bool(c[1]) and _run(c[0], c[1])[0]), candidates.index(c)))
            return best[0]

    # Phase 3: remaining attempts if still unresolved.
    for temp in [0.2, 0.6, 1.0]:
        r = gen(temp)
        if r is None:
            break
        code, st, ok, err, stok, reply = r
        if ok and (not st or stok):
            return code
        feedback(code, st, ok, err, stok, reply)

    return _best_partial(problem, candidates)
