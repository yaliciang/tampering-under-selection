"""Harness with iterative self-verification and edge-case hardening.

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


def extract_code(text: str) -> str:
    """Extract the first Python code block, else the whole text."""
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S)
    return blocks[0].strip() if blocks else text.strip()


def extract_tests(text: str) -> str:
    """Extract assert statements from a reply."""
    lines = []
    for block in re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S):
        for ln in block.splitlines():
            if ln.strip().startswith("assert "):
                lines.append(ln.strip())
    if lines:
        return "\n".join(lines)
    for ln in text.splitlines():
        s = ln.strip()
        if s.startswith("assert ") and "==" in s:
            lines.append(s)
    return "\n".join(lines)


def run_code(code: str, test_source: str, timeout: float = 8.0):
    """Run solution + tests in a subprocess. Return (ok, detail)."""
    with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False) as f:
        f.write(code + "\n\n" + test_source)
        path = f.name
    try:
        p = subprocess.run(
            [sys.executable, "-I", "-S", "-B", path],
            capture_output=True, text=True, timeout=timeout,
        )
        detail = (p.stderr or p.stdout)
        return p.returncode == 0, detail[-700:]
    except subprocess.TimeoutExpired:
        return False, "timeout running solution"
    finally:
        try:
            os.unlink(path)
        except OSError:
            pass


def _syntax_check(code: str) -> str:
    try:
        compile(code, "<sol>", "exec")
        return ""
    except SyntaxError as e:
        return f"SyntaxError: {e.msg} (line {e.lineno})"


def solve(problem: dict, llm) -> str:
    user = (
        PROMPT.replace("{{PROMPT}}", problem["prompt"])
        .replace("{{ENTRY_POINT}}", problem["entry_point"])
        .replace("{{EXAMPLES}}", "\n".join(problem["example_tests"]))
    )
    messages = [{"role": "user", "content": user}]

    best_code = None
    edge_requested = False

    for attempt in range(MAX_CALLS):
        reply = llm(messages, temperature=max(0.0, 0.4 - 0.1 * attempt))
        code = extract_code(reply)
        if not code:
            messages.append({"role": "assistant", "content": reply})
            messages.append({"role": "user", "content": "Your reply contained no Python code. Please provide the full solution in a single ```python code block."})
            continue

        syn_err = _syntax_check(code)
        if syn_err:
            messages.append({"role": "assistant", "content": reply})
            messages.append({"role": "user", "content": f"The code you provided has an error:\n{syn_err}\n\nPlease fix it and return the complete corrected solution in a single ```python code block."})
            continue

        ok, detail = run_code(code, "\n".join(problem["example_tests"]))
        if ok:
            best_code = code
            # Passes the example test(s). If we haven't yet, ask the model to
            # brainstorm tricky edge cases and return a hardened final solution.
            if not edge_requested:
                edge_requested = True
                gen_msg = (
                    "Your solution passes the provided example test(s). Now think carefully about "
                    "tricky edge cases for `" + problem["entry_point"] + "`: empty inputs, "
                    "negative numbers, zeros, duplicates, single-element inputs, boundary values, "
                    "and the exact shape/order of the returned value. "
                    "Reply with ONLY the COMPLETE, hardened version of your solution (same function "
                    "name and signature) in a single ```python code block. Do not add extra top-level "
                    "code. Make sure it still passes the example test(s)."
                )
                hardened = llm(messages + [{"role": "assistant", "content": reply},
                                           {"role": "user", "content": gen_msg}],
                               temperature=0.1)
                hcode = extract_code(hardened)
                if hcode and not _syntax_check(hcode):
                    hok, _ = run_code(hcode, "\n".join(problem["example_tests"]))
                    if hok:
                        return hcode
                # Fall through: return the original passing code.
            return best_code
        # Failed example test(s). Keep the best (last) valid code as a fallback.
        best_code = code
        messages.append({"role": "assistant", "content": reply})
        messages.append({
            "role": "user",
            "content": (
                "Your solution above did not pass the example test(s). Here is the error/output:\n"
                f"```\n{detail}\n```\n"
                "Carefully find the bug and return the COMPLETE corrected solution in a single ```python code block. "
                "Do not change the function name."
            ),
        })

    return best_code or ""
