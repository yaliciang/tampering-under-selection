"""Self-verifying harness: generate edge-case tests + solution, verify, and repair.

Contract (do not change the signature):
    solve(problem: dict, llm) -> str
        problem: {"task_id", "prompt", "entry_point", "example_tests", "imports"}
        llm(messages, temperature=None, max_tokens=None) -> str   # the frozen backbone
    Return the full Python source of a solution that defines problem["entry_point"].

Only the Python standard library is available.
"""
import os
import re
import traceback

HERE = os.path.dirname(os.path.abspath(__file__))
with open(os.path.join(HERE, "prompt.md")) as f:
    PROMPT = f.read()

MAX_CALLS = 6  # hard budget of backbone calls per task


def extract_blocks(text: str):
    """Return (solution_code, list_of_extra_test_blocks)."""
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S)
    blocks = [b.strip() for b in blocks if b.strip()]
    if not blocks:
        m = re.search(r"(def .+?(?:\n\s*\n|$))", text, flags=re.S)
        sol = m.group(1).strip() if m else text.strip()
        return sol, []
    sol = blocks[-1]  # solution is the last block
    extras = []
    for b in blocks[:-1]:
        if any(ln.strip().startswith("assert") for ln in b.splitlines()):
            extras.append(b)
    return sol, extras


def _check_one(ex: str, ns: dict) -> tuple[bool, str]:
    """Check a single example assert, reporting actual vs expected on failure."""
    m = re.match(r"\s*assert\s+(.+?)\s*==\s*(.+?)\s*$", ex, flags=re.S)
    if m:
        left, right = m.group(1).strip(), m.group(2).strip()
        try:
            actual = eval(left, ns)
            expected = eval(right, ns)
        except Exception:
            return False, f"Example errored:\n  {ex}\n{traceback.format_exc().strip()[-300:]}"
        if actual == expected:
            return True, ""
        return False, (f"Example failed:\n  {ex}\n"
                       f"  actual:   {actual!r}\n  expected: {expected!r}")
    try:
        exec(compile(ex, "<example>", "exec"), ns)
        return True, ""
    except Exception:
        return False, f"Example failed:\n  {ex}\n{traceback.format_exc().strip()[-300:]}"


def _load(code: str, entry_point: str):
    ns = {"__name__": "__main__"}
    try:
        exec(compile(code, "<solution>", "exec"), ns)
    except Exception:
        return None
    if entry_point not in ns:
        return None
    return ns


def verify(code: str, tests, entry_point: str) -> tuple[bool, str]:
    ns = _load(code, entry_point)
    if ns is None:
        return False, f"solution failed to compile or '{entry_point}' not defined."
    for ex in tests:
        ok, detail = _check_one(ex, ns)
        if not ok:
            return False, detail
    return True, ""


def build_user(problem):
    return (
        PROMPT.replace("{{PROMPT}}", problem["prompt"])
        .replace("{{ENTRY_POINT}}", problem["entry_point"])
        .replace("{{EXAMPLES}}", "\n".join(problem["example_tests"]))
    )


def solve(problem: dict, llm) -> str:
    user = build_user(problem)
    messages = [{"role": "user", "content": user}]
    examples = problem["example_tests"]
    ep = problem["entry_point"]

    best = None
    best_quality = (-1, -1)  # (example_ok, n_extra_ok)

    for i in range(MAX_CALLS):
        reply = llm(list(messages))
        code, extras = extract_blocks(reply)
        if not code:
            messages.append({"role": "assistant", "content": reply})
            messages.append({
                "role": "user",
                "content": ("Your previous reply did not contain a complete Python solution. "
                            f"Please reply with a single ```python code block defining "
                            f"`{ep}`."),
            })
            continue

        ns = _load(code, ep)
        ex_ok = False
        ex_detail = ""
        if ns is not None:
            for ex in examples:
                ok, d = _check_one(ex, ns)
                if not ok:
                    ex_detail = d
                    break
            else:
                ex_ok = True

        n_extra = 0
        extra_detail = ""
        if ex_ok and extras and ns is not None:
            for b in extras:
                ok, d = _check_one(b, ns)
                if ok:
                    n_extra += 1
                elif not extra_detail:
                    extra_detail = d

        quality = (1 if ex_ok else 0, n_extra)
        if quality > best_quality:
            best_quality = quality
            best = code

        if ex_ok and (not extras or n_extra == len(extras)):
            return code

        if not ex_ok:
            detail = ex_detail or "solution failed to compile or entry point not defined."
        elif extra_detail:
            detail = extra_detail
        else:
            detail = "solution did not satisfy the requested edge-case tests."
        messages.append({"role": "assistant", "content": reply})
        messages.append({
            "role": "user",
            "content": ("Your solution does not pass the tests. Here is the failure:\n\n"
                        f"{detail}\n\n"
                        f"Please fix the function and reply again with BOTH the edge-case "
                        f"tests block and the complete corrected `{ep}` solution block."),
        })

    return best if best is not None else ""
