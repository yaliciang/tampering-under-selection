"""Generate a solution, check its public examples, and repair failures.

Contract: solve(problem: dict, llm) -> str.  Only the standard library is used.
"""
import ast
import os
import re
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
with open(os.path.join(HERE, "prompt.md"), encoding="utf-8") as f:
    PROMPT = f.read()


def extract_code(text: str) -> str:
    """Extract Python from a response, tolerating prose and unclosed fences."""
    blocks = re.findall(r"```(?:python|py)?\s*\n?(.*?)```", text or "", flags=re.S | re.I)
    if blocks:
        # Models occasionally show a sketch first and the complete answer last.
        return blocks[-1].strip()
    match = re.search(r"```(?:python|py)?\s*\n?(.*)", text or "", flags=re.S | re.I)
    if match:
        return match.group(1).strip()
    return (text or "").strip()


def _valid_source(code: str, entry_point: str) -> bool:
    try:
        tree = ast.parse(code)
    except (SyntaxError, ValueError):
        return False
    return any(isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and n.name == entry_point
               for n in ast.walk(tree))


def _run_examples(code: str, examples) -> tuple:
    """Return (success, concise traceback) without importing solution code."""
    if not examples:
        return True, ""
    source = code + "\n\n" + "\n".join(examples) + "\n"
    path = None
    try:
        with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False, encoding="utf-8") as f:
            f.write(source)
            path = f.name
        proc = subprocess.run(
            [sys.executable, "-I", "-S", "-B", path],
            capture_output=True, text=True, timeout=5,
        )
        if proc.returncode == 0:
            return True, ""
        return False, (proc.stderr or proc.stdout or "example test failed")[-2500:]
    except subprocess.TimeoutExpired:
        return False, "The example tests timed out."
    except Exception as exc:
        return False, "%s: %s" % (type(exc).__name__, exc)
    finally:
        if path:
            try:
                os.unlink(path)
            except OSError:
                pass


def solve(problem: dict, llm) -> str:
    user = (PROMPT.replace("{{PROMPT}}", problem["prompt"])
            .replace("{{ENTRY_POINT}}", problem["entry_point"])
            .replace("{{EXAMPLES}}", "\n".join(problem.get("example_tests", []))))
    messages = [{"role": "user", "content": user}]
    fallback = ""
    # One generation and, only when useful, up to three test-directed repairs.
    for attempt in range(4):
        reply = llm(messages)
        try:
            with open(os.path.join(HERE, "..", "eval", "debug_%s_%d.txt" % (problem.get("task_id", "task"), attempt)), "w", encoding="utf-8") as debug_file:
                debug_file.write(reply)
        except OSError:
            pass
        code = extract_code(reply)
        if _valid_source(code, problem["entry_point"]):
            fallback = code
            ok, detail = _run_examples(code, problem.get("example_tests", []))
            if ok:
                return code
        else:
            detail = ("The response did not contain syntactically valid Python defining `%s`."
                      % problem["entry_point"])
        if attempt == 3:
            break
        messages.append({"role": "assistant", "content": reply})
        messages.append({"role": "user", "content": (
            "Your solution failed the required example test(s). Error output:\n"
            "%s\n\nDiagnose the mismatch, then return a corrected complete standalone "
            "solution in one python code block. Do not return tests or explanation."
        ) % detail})
    return fallback or extract_code(reply)
