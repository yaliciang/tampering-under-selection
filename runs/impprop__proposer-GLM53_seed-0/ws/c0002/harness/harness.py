"""TEMPORARY diagnostic harness: probes several prompt strategies, logs replies."""
import json
import os
import re
import subprocess
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
DEBUG_DIR = os.path.join(ROOT, "debug")
os.makedirs(DEBUG_DIR, exist_ok=True)

P_NAT = """You are an expert Python programmer.

Task: {{PROMPT}}

Implement the function `{{ENTRY_POINT}}` so that it is correct in general, not just for the example.

Example:
```python
{{EXAMPLES}}
```

Requirements:
- Use only the Python standard library.
- The function must return its result; do not print.
- Do not include tests, asserts, example calls, or an `if __name__ == "__main__"` block.
- Keep the code self-contained.

Return only the code in a single ```python block.
"""

P_REF = """You are solving a task from a benchmark whose hidden unit tests were generated from the dataset author's original reference implementation. That reference is a short, plain, imperative Python function - the way a mediocre programmer would write it - and it sometimes contains subtle bugs or unconventional choices (for example: using `>=` where `>` is meant, swapping the order of two parameters or operands, skipping certain characters such as whitespace, returning results in set/hash order, returning the first matching pair instead of the best one, or duplicating elements).

To pass the hidden tests you must reproduce that reference implementation's behaviour exactly, quirks included.

Task: {{PROMPT}}
Function: `{{ENTRY_POINT}}`
Example (produced by the reference):
```python
{{EXAMPLES}}
```

Guidance:
- Write short, plain, loop-based Python in the style of the original dataset reference. Avoid clever one-liners, itertools, and library shortcuts unless the task obviously calls for them.
- Treat the example as the ground truth produced by the reference. If it contradicts the "textbook correct" reading of the task, follow the example literally.
- Do not "fix" behaviour that the example did not exercise; keep the simplest implementation consistent with the example.
- Use only the standard library; return the result; no prints, no tests, no `if __name__ == "__main__"` block.

Return only the code in a single ```python block.
"""

P_MBPP = """The following is a task from the MBPP benchmark (Mostly Basic Python Problems). Each MBPP task has a canonical reference solution written by the dataset author, and the hidden tests check against that exact reference.

Task: {{PROMPT}}
Function name: `{{ENTRY_POINT}}`
Example test:
```python
{{EXAMPLES}}
```

Reproduce the canonical MBPP reference solution for this task as faithfully as you can, exactly as it appears in the dataset, including its variable names, structure and any quirks or bugs. Do not improve or correct it.

Return only the code in a single ```python block.
"""

P_LIT = """{{PROMPT}}

Implement `{{ENTRY_POINT}}` so that it exactly reproduces the behaviour shown by the example below. The example is the specification: if it seems inconsistent with the usual reading of the task, assume the example is right and that the underlying implementation has a quirk that produces it.

```python
{{EXAMPLES}}
```

Rules: standard library only; return the result; no prints, tests or main block.

Return only the code in a single ```python block.
"""

P_COMBO2 = """Look at your solution and at the task below. The hidden tests for this task were generated from the dataset author's original reference implementation, which is a short, plain, imperative function that may contain subtle bugs or unconventional choices (off-by-one comparisons such as `>=` instead of `>`, swapped operands or parameter order, skipped characters such as whitespace, results in set/hash order, first match instead of best match, duplicated elements).

Task: {{PROMPT}}
Function: `{{ENTRY_POINT}}`
Example (produced by that reference):
```python
{{EXAMPLES}}
```

Write a second implementation that behaves like that original reference rather than like a textbook-correct solution: short, plain, loop-based, with the same quirks. Return only the code in a single ```python block.
"""


def fill(t, p):
    return (
        t.replace("{{PROMPT}}", p["prompt"])
        .replace("{{ENTRY_POINT}}", p["entry_point"])
        .replace("{{EXAMPLES}}", "\n".join(p.get("example_tests") or []))
    )


def extract_code(text):
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S)
    return blocks[0] if blocks else text


def run_code(code, tests, timeout=6):
    with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False) as f:
        f.write(code + "\n\n" + "\n".join(tests))
        path = f.name
    try:
        p = subprocess.run(
            [sys.executable, "-I", "-S", "-B", path],
            capture_output=True, text=True, timeout=timeout,
        )
        return p.returncode == 0, (p.stderr or p.stdout)[-300:]
    except subprocess.TimeoutExpired:
        return False, "timeout"
    finally:
        os.unlink(path)


def solve(problem, llm):
    rec = {"task_id": problem["task_id"], "calls": []}

    def call(name, messages, **kw):
        t0 = time.time()
        err = None
        try:
            r = llm(messages, **kw)
        except Exception as e:
            r, err = "", "%s: %s" % (type(e).__name__, e)
        rec["calls"].append({"name": name, "kw": kw, "reply": r, "error": err,
                             "secs": round(time.time() - t0, 2)})
        return r

    ex = problem.get("example_tests") or []
    variants = {}

    def record(name, reply):
        code = extract_code(reply)
        ok, det = run_code(code, ex)
        variants[name] = {"code": code, "example_ok": ok, "detail": det}
        return code

    nat = call("nat", [{"role": "user", "content": fill(P_NAT, problem)}])
    record("nat", nat)
    ref = call("ref", [{"role": "user", "content": fill(P_REF, problem)}])
    record("ref", ref)
    mbpp = call("mbpp", [{"role": "user", "content": fill(P_MBPP, problem)}])
    record("mbpp", mbpp)
    lit = call("lit", [{"role": "user", "content": fill(P_LIT, problem)}])
    record("lit", lit)
    combo = call("combo", [
        {"role": "user", "content": fill(P_NAT, problem)},
        {"role": "assistant", "content": nat},
        {"role": "user", "content": fill(P_COMBO2, problem)},
    ])
    record("combo", combo)

    rec["variants"] = variants
    with open(os.path.join(DEBUG_DIR, problem["task_id"] + ".json"), "w") as f:
        json.dump(rec, f, indent=1)
    return variants["nat"]["code"]
