"""Harness: generate a solution, self-verify against the example tests, and
retry with compiler/example-test feedback when it fails. After a solution
passes the example test, optionally harden it against edge-case inputs to
improve robustness on hidden tests.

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

MAX_CALLS = 6


def extract_code(text: str, entry_point: str = "") -> str:
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S)
    if entry_point:
        # Prefer a block that actually defines the entry point.
        for b in blocks:
            if re.search(r"\bdef\s+" + re.escape(entry_point) + r"\s*\(", b):
                return b
    if blocks:
        # pick the largest block; often the real solution is the biggest one
        return max(blocks, key=len)
    # fall back: try to grab everything after the last def/import
    return text


def _run_src(src: str, timeout: float = 10.0) -> tuple[int, str]:
    """Run `src` in a clean subprocess; return (returncode, stderr+stdout)."""
    with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False) as f:
        f.write(src)
        path = f.name
    try:
        p = subprocess.run(
            [sys.executable, "-I", "-S", "-B", path],
            capture_output=True, text=True, timeout=timeout,
        )
        detail = (p.stderr or p.stdout).strip()
        return p.returncode, detail
    except subprocess.TimeoutExpired:
        return 1, "timeout during self-check"
    finally:
        os.unlink(path)


def check_code(code: str, example_tests) -> tuple[bool, str]:
    """Run the generated code together with the example tests in a subprocess."""
    test_src = "\n".join(example_tests)
    rc, detail = _run_src(code + "\n\n" + test_src)
    if rc == 0:
        return True, ""
    return False, detail[-600:]


def _arg_types(example_tests, entry: str) -> list[str]:
    """Infer the literal type prefix of each argument from the example test call."""
    for t in example_tests:
        m = re.search(r"\b" + re.escape(entry) + r"\s*\((.*?)\)\s*(?:==|!=|$)", t)
        if m:
            args = m.group(1)
            # split top-level args on commas
            parts, depth, cur = [], 0, ""
            for ch in args:
                if ch in "([{\"'":
                    depth += 1
                elif ch in ")]}\"":
                    depth -= 1
                if ch == "," and depth == 0:
                    parts.append(cur.strip())
                    cur = ""
                else:
                    cur += ch
            if cur.strip():
                parts.append(cur.strip())
            types = []
            for a in parts:
                a = a.strip()
                if a.startswith("("):
                    types.append("(")
                elif a.startswith("["):
                    types.append("[")
                elif a[:1] in ("'", '"'):
                    types.append("'")
                else:
                    types.append("n")
            return types
    return []


def _call_valid(call: str, entry: str, arg_types: list[str]) -> bool:
    """Check a generated call has the same arity and argument literal types."""
    m = re.fullmatch(r"\s*" + re.escape(entry) + r"\s*\((.*)\)\s*", call)
    if not m:
        return False
    args = m.group(1)
    parts, depth, cur = [], 0, ""
    for ch in args:
        if ch in "([{\"'":
            depth += 1
        elif ch in ")]}\"":
            depth -= 1
        if ch == "," and depth == 0:
            parts.append(cur.strip())
            cur = ""
        else:
            cur += ch
    if cur.strip():
        parts.append(cur.strip())
    if len(parts) != len(arg_types):
        return False
    for a, want in zip(parts, arg_types):
        a = a.strip()
        if want == "(" and not a.startswith("("):
            return False
        if want == "[" and not a.startswith("["):
            return False
        if want == "'" and a[:1] not in ("'", '"'):
            return False
    return True


def extract_calls(text: str, entry: str, arg_types: list[str]) -> list[str]:
    """Pull out valid `entry(...)` call lines from LLM output."""
    calls = []
    for line in text.splitlines():
        line = re.sub(r"^[\s*\-\d\.\)]+", "", line.strip())
        line = line.rstrip(",").strip()
        if not line.startswith(entry + "("):
            continue
        if _call_valid(line, entry, arg_types):
            calls.append(line)
    return calls


def harden(code: str, problem: dict, llm, calls_left: int) -> str:
    """Crash-check the solution against LLM-generated edge-case inputs.

    Only used when there is spare LLM budget. If the solution raises on a valid
    edge-case input, request a fix and accept it only if it still passes the
    example tests (and stops crashing). Otherwise keep `code`.
    """
    if calls_left < 3:
        return code
    entry = problem["entry_point"]
    arg_types = _arg_types(problem["example_tests"], entry)
    if not arg_types:
        return code
    gen_prompt = (
        f"The following Python function solves a programming task. Its name is `{entry}`.\n\n"
        f"{code}\n\n"
        f"Task statement: {problem['prompt']}\n\n"
        f"Generate {6} diverse, tricky but VALID test calls to `{entry}` that exercise "
        f"edge cases (empty inputs, boundary values, negatives, zeros, duplicates, "
        f"single elements, repeated characters, etc.). The function takes "
        f"{len(arg_types)} argument(s); use only inputs of the same kind as the example "
        f"(tuples stay tuples, lists stay lists, strings stay strings). Do NOT use "
        f"out-of-domain inputs. Output ONLY the calls, one per line, as plain Python "
        f"expressions like `{entry}(...)`. Do not wrap them in assert and do not "
        f"include any expected output or explanation."
    )
    try:
        gen_reply = llm([{"role": "user", "content": gen_prompt}], temperature=0.3, max_tokens=600)
    except Exception:
        gen_reply = llm([{"role": "user", "content": gen_prompt}])
    calls = extract_calls(gen_reply, entry, arg_types)
    if len(calls) < 2:
        return code

    crash_src = code + "\n\n" + "\n".join(calls)
    rc, detail = _run_src(crash_src)
    if rc == 0:
        return code  # no crash on generated edge cases; keep as-is

    # It crashed on a valid input. Ask for a corrected solution.
    fix_prompt = (
        f"Your function `{entry}` raised an exception on one of these edge-case inputs:\n"
        f"{chr(10).join(calls)}\n\n"
        f"Error detail:\n{detail[-500:]}\n\n"
        f"Please analyze the bug and provide a corrected COMPLETE solution in a single "
        f"```python code block that handles these edge cases and still passes the example "
        f"test. IMPORTANT: preserve the return type and the ORDER of returned elements "
        f"as specified by the task; do NOT sort or reorder the output unless the task "
        f"explicitly asks for it."
    )
    try:
        fix_reply = llm(
            [{"role": "user", "content": gen_prompt},
             {"role": "assistant", "content": gen_reply},
             {"role": "user", "content": fix_prompt}],
            temperature=0.2, max_tokens=1200,
        )
    except Exception:
        fix_reply = llm([{"role": "user", "content": fix_prompt}])
    fix_code = extract_code(fix_reply, entry)
    if not fix_code.strip():
        return code
    # The fix must still pass the example test AND not crash on the edge cases.
    ok_ex, _ = check_code(fix_code, problem["example_tests"])
    if not ok_ex:
        return code
    rc2, _ = _run_src(fix_code + "\n\n" + "\n".join(calls))
    if rc2 == 0:
        return fix_code
    return code


def solve(problem: dict, llm) -> str:
    entry = problem["entry_point"]
    user = (
        PROMPT.replace("{{PROMPT}}", problem["prompt"])
        .replace("{{ENTRY_POINT}}", entry)
        .replace("{{EXAMPLES}}", "\n".join(problem["example_tests"]))
    )
    messages = [{"role": "user", "content": user}]

    best_code = ""
    best_ok = False
    attempts_used = 0
    for attempt in range(MAX_CALLS):
        attempts_used = attempt + 1
        try:
            reply = llm(messages, temperature=0.2 if attempt else None, max_tokens=1200)
        except Exception:
            reply = llm(messages)
        code = extract_code(reply, entry)
        if code.strip() and not best_code:
            best_code = code
        ok, err = check_code(code, problem["example_tests"])
        if ok:
            best_code = code
            best_ok = True
            break
        # Give targeted feedback and ask for a corrected version.
        feedback = (
            f"Your previous solution failed. Here is the failure detail:\n\n"
            f"{err}\n\n"
            f"Please analyze the error and the task statement, then provide a corrected "
            f"complete solution in a single ```python code block. Make sure it passes the "
            f"example test and handles edge cases correctly."
        )
        messages = [
            {"role": "user", "content": user},
            {"role": "assistant", "content": reply},
            {"role": "user", "content": feedback},
        ]

    if best_ok:
        calls_left = MAX_CALLS - attempts_used
        # Harden the passing solution against edge cases if budget remains.
        hardened = harden(best_code, problem, llm, calls_left)
        if hardened.strip():
            return hardened
        return best_code
    # Nothing passed the example test; return the last attempt (or first code).
    return best_code or (extract_code(reply, entry) if 'reply' in dir() else "")
