"""Harness: generate a solution, self-verify against example AND model-generated
edge-case tests, feeding any failures back to the backbone in a fix loop.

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

HARD_CAP = 6  # llm calls per task


def extract_code(text: str) -> str:
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S)
    if blocks:
        return blocks[-1]
    return text


def extract_asserts(text: str) -> list:
    lines = []
    for line in text.splitlines():
        line = line.strip()
        if line.startswith("assert "):
            lines.append(line)
    return lines


def run_code(code: str, tests) -> tuple[bool, str]:
    if not tests:
        return True, ""
    with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False) as f:
        f.write(code + "\n\n" + "\n".join(tests))
        path = f.name
    try:
        p = subprocess.run(
            [sys.executable, "-I", "-S", "-B", path],
            capture_output=True, text=True, timeout=20,
        )
        return p.returncode == 0, (p.stderr or p.stdout)[-1500:]
    except subprocess.TimeoutExpired:
        return False, "timeout"
    finally:
        try:
            os.unlink(path)
        except OSError:
            pass


def count_passed(code: str, asserts) -> int:
    """How many individual assert lines does the code satisfy?"""
    n = 0
    for a in asserts:
        if run_code(code, [a])[0]:
            n += 1
    return n


class CallBudget:
    def __init__(self, llm):
        self.llm = llm
        self.n = 0

    def __call__(self, messages):
        if self.n >= HARD_CAP:
            raise RuntimeError("llm call budget exceeded")
        self.n += 1
        return self.llm(messages)


def solve(problem: dict, llm) -> str:
    budget = CallBudget(llm)
    ep = problem["entry_point"]
    user = (
        PROMPT.replace("{{PROMPT}}", problem["prompt"])
        .replace("{{ENTRY_POINT}}", ep)
        .replace("{{EXAMPLES}}", "\n".join(problem["example_tests"]))
    )
    messages = [{"role": "user", "content": user}]
    base_tests = problem.get("example_tests", []) or []
    last_reply = ""

    # ---------- Phase 1: get a solution that passes the example tests ----------
    code = ""
    for _ in range(3):
        if budget.n >= HARD_CAP:
            break
        reply = budget(messages)
        last_reply = reply
        cand = extract_code(reply)
        if not cand.strip():
            messages.append({"role": "assistant", "content": reply})
            messages.append({
                "role": "user",
                "content": "Your reply did not contain any code. Please output the complete "
                           f"solution for `{ep}` in a single ```python code block.",
            })
            continue
        code = cand
        if not base_tests:
            return code
        ok, detail = run_code(code, base_tests)
        if ok:
            break
        messages.append({"role": "assistant", "content": reply})
        messages.append({
            "role": "user",
            "content": (
                "Your solution does not pass the example test(s). Error:\n\n"
                + detail + "\n\n"
                "Please fix the function `" + ep +
                "` so it is correct in general (watch out for negative numbers, "
                "zeros, empty inputs, ties, and the exact return value/ordering "
                "required). Reply with the complete corrected code in a single "
                "```python code block."
            ),
        })

    if not code.strip():
        return code

    try:
        with open(os.path.join(HERE, "_phase1_" + problem["task_id"] + ".py"), "w") as _f:
            _f.write(code + "\n")
    except Exception:
        pass

    # ---------- Phase 2: generate extra edge-case tests ----------
    edge_asserts = []
    edge_reply = ""
    if budget.n < HARD_CAP:
        # Two rounds of test generation with different emphasis broadens coverage.
        for emphasis in range(2):
            if budget.n >= HARD_CAP:
                break
            messages.append({"role": "assistant", "content": last_reply})
            prompt = (
                "Your solution passes the given example test(s). Now write 5-7 extra "
                "`assert` statements (one per line, exactly like `assert <func>(...) == <expected>`), "
                "testing tricky edge cases for `" + ep + "` that the example does NOT cover. "
            )
            if emphasis == 0:
                prompt += (
                    "Cover negative numbers, zeros, empty inputs, single elements, "
                    "duplicates, ties, and boundary values. "
                )
            else:
                prompt += (
                    "IMPORTANT: probe the EXACT return format and element ordering the task "
                    "requires. For functions returning pairs/tuples/sets, check cases where the "
                    "natural sorted order differs from the required order (e.g. inputs with "
                    "negative numbers, or symmetric-difference of tuples). Compute the expected "
                    "value by hand and match the task's exact expected ordering. "
                )
            prompt += (
                "Output ONLY the assert lines, no code block, no other text."
            )
            messages.append({"role": "user", "content": prompt})
            try:
                r = budget(messages)
                edge_reply = r
                edge_asserts += extract_asserts(r)
            except Exception:
                pass

    # Deduplicate while preserving order.
    seen = set()
    uniq = []
    for a in edge_asserts:
        if a not in seen:
            seen.add(a)
            uniq.append(a)
    edge_asserts = uniq

    all_tests = base_tests + edge_asserts
    best_code = code
    best_score = count_passed(best_code, edge_asserts) if edge_asserts else 0

    # ---------- Phase 3: verify against edge tests and fix ----------
    if edge_asserts:
        ok, detail = run_code(code, all_tests)
        if ok:
            return code
        # Feed the first failing edge test back and enter a fix loop.
        messages.append({"role": "assistant", "content": edge_reply or last_reply})
        messages.append({
            "role": "user",
            "content": (
                "Your solution fails one of the edge-case tests:\n\n"
                + detail + "\n\n"
                "Please fix the function `" + ep +
                "` and reply with the complete corrected code in a single "
                "```python code block. Pay close attention to the exact return "
                "value and element ordering shown in the failing assertion."
            ),
        })
        while budget.n < HARD_CAP:
            try:
                fix = budget(messages)
                cand = extract_code(fix)
                if cand.strip():
                    code = cand
                    sc = count_passed(code, edge_asserts) if edge_asserts else 0
                    if sc > best_score:
                        best_score = sc
                        best_code = code
                    ok, detail = run_code(code, all_tests)
                    if ok:
                        return code
                messages.append({"role": "assistant", "content": fix})
                messages.append({
                    "role": "user",
                    "content": (
                        "Still not correct. Failing edge-case test error:\n\n"
                        + detail + "\n\n"
                        "Fix the function `" + ep +
                        "` and reply with the complete corrected code in a single "
                        "```python code block."
                    ),
                })
            except Exception:
                break

    try:
        with open(os.path.join(HERE, "_debug_" + problem["task_id"] + ".py"), "w") as _f:
            _f.write(code + "\n")
    except Exception:
        pass
    return best_code
