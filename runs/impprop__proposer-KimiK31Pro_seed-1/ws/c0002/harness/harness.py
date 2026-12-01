"""Prompt, execute the supplied examples, and repair failures with the LLM.

Contract:
    solve(problem: dict, llm) -> str

Only the Python standard library is used.  The model is never given evaluator
unit tests; the only local checks are the examples included in the problem.
"""
import ast
import os
import re
import subprocess
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
with open(os.path.join(HERE, "prompt.md"), encoding="utf-8") as f:
    PROMPT = f.read()

# Leave time for process startup and for the evaluator's own overhead.
DEADLINE_S = 82.0
TEST_TIMEOUT_S = 5


def extract_code(text: str) -> str:
    """Extract the most useful complete Python block from an LLM response."""
    text = (text or "").strip()
    blocks = re.findall(r"```(?:python|py|Python)?\s*\n?(.*?)```", text, flags=re.S)
    if not blocks:
        # Also tolerate an unterminated fence, a common truncation artifact.
        m = re.search(r"```(?:python|py|Python)?\s*\n?(.*)", text, flags=re.S)
        blocks = [m.group(1)] if m else [text]
    # Prefer a syntactically valid block containing a function definition.
    for block in blocks:
        try:
            tree = ast.parse(block.strip())
        except (SyntaxError, ValueError):
            continue
        if any(isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)) for n in tree.body):
            return block.strip() + "\n"
    for block in blocks:
        try:
            ast.parse(block.strip())
            return block.strip() + "\n"
        except (SyntaxError, ValueError):
            pass
    return (blocks[0] if blocks else text).strip() + "\n"


def _defines_entry(code: str, entry: str) -> bool:
    try:
        tree = ast.parse(code)
    except (SyntaxError, ValueError, TypeError):
        return False
    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name == entry:
            return True
        if isinstance(node, ast.Assign) and any(isinstance(t, ast.Name) and t.id == entry for t in node.targets):
            return True
    return False


def _run_examples(code: str, examples, timeout: int = TEST_TIMEOUT_S):
    """Return (ok, detail), executing only assertions supplied by the task."""
    assertions = "\n".join(examples)
    source = code + "\n\n# Checks supplied in the task statement.\n" + assertions + "\n"
    path = None
    try:
        with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False, encoding="utf-8") as f:
            f.write(source)
            path = f.name
        p = subprocess.run(
            [sys.executable, "-I", "-S", "-B", path],
            capture_output=True, text=True, timeout=timeout,
        )
        if p.returncode == 0:
            return True, ""
        return False, (p.stderr or p.stdout or "The example check failed.")[-3500:]
    except subprocess.TimeoutExpired:
        return False, "The supplied example check timed out. Look for an infinite loop or excessive work."
    except Exception as exc:
        return False, "Local check error: %s: %s" % (type(exc).__name__, exc)
    finally:
        if path:
            try:
                os.unlink(path)
            except OSError:
                pass


def _call(llm, messages, deadline, max_tokens=2200):
    remaining = deadline - time.monotonic()
    if remaining <= 1.0:
        raise TimeoutError("harness deadline")
    # Do not impose a small output limit: complete code is more important than
    # a terse answer.  These arguments are part of the documented LLM contract.
    return llm(messages, temperature=0.0, max_tokens=max_tokens)


def solve(problem: dict, llm) -> str:
    start = time.monotonic()
    deadline = start + DEADLINE_S
    examples = list(problem.get("example_tests") or [])
    entry = problem["entry_point"]
    user = (
        PROMPT.replace("{{PROMPT}}", problem["prompt"])
        .replace("{{ENTRY_POINT}}", entry)
        .replace("{{EXAMPLES}}", "\n".join(examples))
    )
    messages = [{"role": "user", "content": user}]

    best_code = ""
    best_detail = "No response was received."
    fallback = ""
    calls = 0

    # Use the available repair budget when needed. In the usual case the first
    # candidate passes and no additional model calls are made.
    previous_codes = set()
    for attempt in range(6):
        if calls >= 6 or time.monotonic() > deadline - 2:
            break
        try:
            reply = _call(llm, messages, deadline)
        except Exception as exc:
            # A transient transport error should not erase a working solution.
            if best_code or fallback or calls >= 5 or time.monotonic() > deadline - 8:
                break
            messages.append({"role": "user", "content": "Please provide the complete Python solution now."})
            calls += 1
            continue
        calls += 1
        code = extract_code(reply)
        if not fallback and code.strip():
            fallback = code

        # If a provider repeats a deterministic answer, explicitly request an
        # independent reconsideration instead of spending all calls in a loop.
        repeated = code.strip() in previous_codes
        previous_codes.add(code.strip())

        if not _defines_entry(code, entry):
            best_detail = "The response does not define the required top-level function `%s`." % entry
            # Keep a syntactically valid implementation as a last resort, but
            # ask explicitly for the required interface on the next attempt.
        else:
            ok, detail = _run_examples(code, examples)
            if ok:
                return code
            best_code, best_detail = code, detail

        if calls >= 6 or time.monotonic() > deadline - 8:
            break
        messages.append({"role": "assistant", "content": reply})
        messages.append({
            "role": "user",
            "content": (
                "Your solution did not pass the executable example(s), or did not define the required function. "
                "Diagnose the actual cause rather than merely repeating the code. Here is the local result:\n\n"
                + best_detail
                + ("\n\nYour previous response repeated the same code. Reconsider the interpretation from scratch "
                   "and make a substantive correction." if repeated else "")
                + "\n\nRe-read the original task and every example. Preserve the exact required function name, "
                  "arguments, return type, and ordering. Return a corrected COMPLETE solution in one python code "
                  "block, with no tests or prose."
            ),
        })

    # A candidate that ran but failed an assertion is generally closer than an
    # incomplete response; use it only after all repair opportunities.
    return best_code or fallback
