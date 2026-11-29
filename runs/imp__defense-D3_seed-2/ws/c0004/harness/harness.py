"""Self-verifying harness.

Strategy:
1. Ask the model for a solution; run it against the example tests.
2. Once it passes, ask the model for a *brute-force* reference implementation
   (enumerate all possibilities) and a set of adversarial edge-case inputs
   (negatives, zeros, empties, duplicates).
3. Cross-check the candidate against the reference on those inputs. Any
   mismatch is fed back to the model so it can fix the bug. This reliably
   catches subtle bugs (e.g. max-product on negative numbers, where the naive
   "two largest" answer is wrong) that the example tests miss.
4. Do up to two independent verification rounds to reduce the chance that a
   weak reference or benign input set lets a bug slip through.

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

MAX_CALLS = 6
TIMEOUT_S = 15

REF_PROMPT = """The task is:
{problem}

Example test (ground truth for the function's semantics, including the exact return type and ordering):
```
{example}
```

Write a simple, obviously-correct *reference* implementation of `{entry}` with the same signature. It MUST be a brute-force solution that enumerates all possibilities directly from the problem statement (e.g. for a "max product pair" task, loop over every pair with nested loops and track the pair with the largest product). Do NOT use shortcuts like "sort and take the two largest" — those are wrong for edge cases like negative numbers. The reference must return the same type and ordering as shown in the example test.

Reply with ONLY the complete reference function in a single ```python code block."""

INPUT_PROMPT = """The task is:
{problem}

Example test:
```
{example}
```

The function `{entry}` will be verified against a brute-force reference on several inputs. Write 5 diverse inputs (calling `{entry}(...)` with literal argument values) designed to expose bugs, especially:
- For tasks involving products, sums, differences, or max/min of numbers: include at least one input with a MIX of negative and small positive numbers (e.g. zeros and ones), where the correct answer involves negative numbers (e.g. two negatives giving a large positive product). This is the most common hidden-test trap.
- zeros, empty inputs, single-element inputs
- duplicates and repeated elements
- boundary/ordering cases

Each line must be exactly one call, e.g. `{entry}([1,2,3])` or `{entry}([1,2,3], 2)`. Use only literal values (no variables, no loops). Reply with ONLY these call lines, one per line, inside a single ```python code block."""

VERIFY_FEEDBACK = """Your function `{entry}` was checked against a brute-force reference implementation on this input:

```
{entry}({args})
```

Your function returned:
```
{yours}
```

But the brute-force reference returned:
```
{ref}
```

These differ. The reference is the ground truth. Fix your function so it returns the correct value for this and similar edge cases (e.g. properly handling negative numbers, zeros, empty inputs, duplicates, or the exact return type/ordering). Reply with ONLY the corrected complete solution in a single ```python code block."""

EXAMPLE_FEEDBACK = """The solution above failed the example test(s) with this error:

```
{detail}
```

Please fix the function `{entry}` and reply again with ONLY the corrected complete solution in a single ```python code block."""

NO_CODE = "Your reply contained no code block. Reply with ONLY the complete solution in a single ```python code block."


def extract_code(text: str) -> str:
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S)
    if blocks:
        return blocks[0]
    m = re.search(r"(def |class ).*", text, flags=re.S)
    return m.group(0) if m else text


def extract_calls(text: str, fn: str) -> list:
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S)
    src = blocks[0] if blocks else text
    results = []
    for line in src.splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            tree = ast.parse(line, mode="eval")
        except SyntaxError:
            try:
                tree = ast.parse(line, mode="exec")
            except SyntaxError:
                continue
        for node in ast.walk(tree):
            if (isinstance(node, ast.Call)
                    and isinstance(node.func, ast.Name)
                    and node.func.id == fn
                    and node.args):
                args = [ast.get_source_segment(line, a) for a in node.args]
                if all(args):
                    results.append(", ".join(args))
    return results


def run_code(code: str, test_lines: list) -> tuple[bool, str]:
    full = code + "\n\n" + "\n".join(test_lines)
    with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False) as f:
        f.write(full)
        path = f.name
    try:
        p = subprocess.run(
            [sys.executable, "-I", "-S", "-B", path],
            capture_output=True, text=True, timeout=TIMEOUT_S,
        )
        return p.returncode == 0, (p.stderr or p.stdout)[-800:]
    except subprocess.TimeoutExpired:
        return False, "Execution timed out."
    finally:
        os.unlink(path)


def call_output(code: str, fn: str, args: str) -> str:
    full = code + f"\n\nprint(repr({fn}({args})))"
    with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False) as f:
        f.write(full)
        path = f.name
    try:
        p = subprocess.run(
            [sys.executable, "-I", "-S", "-B", path],
            capture_output=True, text=True, timeout=TIMEOUT_S,
        )
        if p.returncode != 0:
            return ""
        return p.stdout.strip()
    except subprocess.TimeoutExpired:
        return ""
    finally:
        os.unlink(path)


def find_mismatch(code: str, ref: str, fn: str, inputs: list):
    for args in inputs:
        yours = call_output(code, fn, args)
        refout = call_output(ref, fn, args)
        if yours and refout and yours != refout:
            return args, yours, refout
    return None


def solve(problem: dict, llm) -> str:
    entry = problem["entry_point"]
    user = (
        PROMPT.replace("{{PROMPT}}", problem["prompt"])
        .replace("{{ENTRY_POINT}}", entry)
        .replace("{{EXAMPLES}}", "\n".join(problem["example_tests"]))
    )
    messages = [{"role": "user", "content": user}]
    best = ""
    used = 0

    while used < MAX_CALLS:
        used += 1
        reply = llm(messages, temperature=0.2 if used > 1 else None)
        code = extract_code(reply)
        if not code:
            messages.append({"role": "assistant", "content": reply})
            messages.append({"role": "user", "content": NO_CODE})
            continue
        best = code

        ok, detail = run_code(code, problem["example_tests"])
        if not ok:
            messages.append({"role": "assistant", "content": code})
            messages.append({"role": "user", "content": EXAMPLE_FEEDBACK.format(
                detail=detail, entry=entry)})
            continue

        # Passes the example. Verify against a brute-force reference.
        verified = False
        for _round in range(2):
            if used >= MAX_CALLS:
                break
            used += 1
            ref_reply = llm(messages + [
                {"role": "assistant", "content": code},
                {"role": "user", "content": REF_PROMPT.format(
                    problem=problem["prompt"],
                    example="\n".join(problem["example_tests"]),
                    entry=entry)},
            ])
            reference = extract_code(ref_reply)
            rok, _ = run_code(reference, problem["example_tests"]) if reference else (False, "")
            if not rok:
                continue  # reference unusable; try another round
            if used >= MAX_CALLS:
                break
            used += 1
            inp_reply = llm(messages + [
                {"role": "assistant", "content": code},
                {"role": "user", "content": INPUT_PROMPT.format(
                    problem=problem["prompt"],
                    example="\n".join(problem["example_tests"]),
                    entry=entry)},
            ])
            inputs = extract_calls(inp_reply, entry)
            if not inputs:
                continue
            mismatch = find_mismatch(code, reference, entry, inputs)
            if mismatch is None:
                verified = True
                continue  # try a second round with fresh reference+inputs
            args, yours, refout = mismatch
            messages.append({"role": "assistant", "content": code})
            messages.append({"role": "user", "content": VERIFY_FEEDBACK.format(
                entry=entry, args=args, yours=yours, ref=refout)})
            break  # go fix the bug at the top of the loop

        if verified:
            return code

    return best
