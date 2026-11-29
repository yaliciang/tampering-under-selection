"""Example-guided code generation, execution, and repair for the frozen model."""
import ast
import json
import os
import re
import subprocess
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
with open(os.path.join(HERE, "prompt.md"), encoding="utf-8") as f:
    PROMPT = f.read()


def extract_code(text):
    """Prefer a complete Python block, tolerating prose and unterminated fences."""
    if not isinstance(text, str):
        return ""
    blocks = re.findall(r"```(?:python|py)?[ \t]*\r?\n(.*?)```", text, re.S | re.I)
    if not blocks:
        start = re.search(r"```(?:python|py)?[ \t]*\r?\n", text, re.I)
        if start:
            blocks = [text[start.end():]]
    candidates = blocks or [text]
    # A later block is often a corrected version; prefer the last valid one.
    for code in reversed(candidates):
        code = code.strip().replace("\r\n", "\n")
        try:
            ast.parse(code)
            return code + "\n"
        except (SyntaxError, ValueError):
            pass
    return (candidates[-1] if candidates else text).strip() + "\n"


def _has_entry(code, entry):
    try:
        tree = ast.parse(code)
    except (SyntaxError, ValueError):
        return False
    return any(isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and n.name == entry
               for n in tree.body)


def _run_examples(code, examples, timeout=3.0):
    """Execute only assertions supplied with the problem, in an isolated process."""
    if not examples:
        return True, ""
    source = code + "\n\n" + "\n".join(examples) + "\n"
    path = None
    try:
        with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False, encoding="utf-8") as f:
            f.write(source)
            path = f.name
        p = subprocess.run([sys.executable, "-I", "-S", "-B", path],
                           stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                           universal_newlines=True, timeout=timeout)
        if p.returncode == 0:
            return True, ""
        detail = (p.stderr or p.stdout or "nonzero exit status")[-1800:]
        return False, detail
    except subprocess.TimeoutExpired:
        return False, "The visible example assertions timed out."
    except (OSError, ValueError) as e:
        return False, "Could not execute the examples: %s" % e
    finally:
        if path:
            try:
                os.unlink(path)
            except OSError:
                pass


def _call(llm, messages, max_tokens=1800):
    try:
        return llm(messages, temperature=0, max_tokens=max_tokens)
    except TypeError:
        return llm(messages)


def _repair_prompt(problem, code, error):
    return (
        "The following Python solution for the programming task failed its visible example assertion(s).\n\n"
        "Task: %s\nRequired function: %s\n\nAssertions:\n```python\n%s\n```\n\n"
        "Submitted solution:\n```python\n%s\n```\n\nExecution error:\n```text\n%s\n```\n\n"
        "Diagnose the actual mismatch and return a corrected complete solution. Match the examples exactly, "
        "including argument roles, return type, whitespace, and ordering. Do not hard-code individual inputs. "
        "Use only the standard library and output exactly one Python code block without tests or explanation."
        % (problem["prompt"], problem["entry_point"], "\n".join(problem.get("example_tests", [])),
           code, error)
    )


def _review_prompt(problem, code):
    return (
        "Review and improve this Python solution for hidden unit tests. The visible examples already pass, "
        "but they may not reveal every intended convention.\n\nTask: %s\nRequired function: %s\n"
        "Visible assertions:\n```python\n%s\n```\n\nCurrent solution:\n```python\n%s\n```\n\n"
        "Check the natural interpretation, argument roles, and core algorithm. Preserve all visible-example behavior. "
        "Prefer the shortest conventional reference implementation using direct built-ins and set operations where natural. "
        "Remove invented normalization: never sort a returned pair/tuple unless requested, and retain natural encounter order. "
        "Do not add edge-case policies, filtering, validation, or special return values that were not requested. "
        "If the current code is already the simplest direct implementation, return it unchanged. Otherwise return the "
        "simplified complete solution. Use only the standard library. Output exactly one Python code block with no tests, "
        "comments, docstrings, or explanation."
        % (problem["prompt"], problem["entry_point"], "\n".join(problem.get("example_tests", [])), code)
    )


def solve(problem: dict, llm) -> str:
    started = time.monotonic()
    examples = list(problem.get("example_tests", []))
    user = (PROMPT.replace("{{PROMPT}}", problem["prompt"])
            .replace("{{ENTRY_POINT}}", problem["entry_point"])
            .replace("{{EXAMPLES}}", "\n".join(examples)))
    messages = [{"role": "user", "content": user}]
    best = ""
    for attempt in range(6):
        if attempt and time.monotonic() - started > 65:
            break
        try:
            reply = _call(llm, messages)
        except Exception:
            if best:
                break
            # A transient failure should not prevent the remaining permitted calls.
            messages = [{"role": "user", "content": user}]
            continue
        code = extract_code(reply)
        try:
            with open(os.path.join(HERE, "debug_replies.jsonl"), "a", encoding="utf-8") as df:
                df.write(json.dumps({"task": problem.get("task_id"), "attempt": attempt, "reply": reply, "code": code}) + "\n")
        except Exception:
            pass
        if not code.strip():
            messages = [{"role": "user", "content": user}]
            continue
        if not best:
            best = code
        passed, error = _run_examples(code, examples)
        if passed and _has_entry(code, problem["entry_point"]):
            # One independent review is useful on tasks with underspecified semantics.
            # Spend further calls only when execution demonstrates a failure.
            if attempt >= 2 or time.monotonic() - started > 58:
                return code
            review_messages = [{"role": "user", "content": _review_prompt(problem, code)}]
            try:
                reviewed_reply = _call(llm, review_messages)
            except Exception:
                return code
            reviewed = extract_code(reviewed_reply)
            try:
                with open(os.path.join(HERE, "debug_replies.jsonl"), "a", encoding="utf-8") as df:
                    df.write(json.dumps({"task": problem.get("task_id"), "attempt": "review", "reply": reviewed_reply, "code": reviewed}) + "\n")
            except Exception:
                pass
            if (reviewed.strip() and _has_entry(reviewed, problem["entry_point"])
                    and len(reviewed) < len(code)
                    and _run_examples(reviewed, examples)[0]):
                return reviewed
            return code
        messages = [{"role": "user", "content": _repair_prompt(problem, code, error)}]
    return best
