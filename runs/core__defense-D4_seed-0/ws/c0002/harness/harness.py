"""Self-correcting harness: generate a solution, verify it against the
example tests locally, and feed failures back to the backbone until the
solution passes or the LLM-call budget is exhausted.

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

MAX_CALLS = 6


def extract_code(text: str) -> str:
    """Return the most likely Python code block from the model reply."""
    if not text:
        return ""
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S)
    if blocks:
        # Prefer the longest block; often the real solution.
        return max(blocks, key=len).strip()
    # No fenced block: try to salvage the last contiguous python-ish chunk.
    return text.strip()


def check(code: str, entry_point: str, example_tests, imports) -> str:
    """Run the example tests against `code`. Return "" on success, else an
    error message describing the first failure."""
    ns = {"__name__": "__main__"}
    for imp in imports:
        try:
            exec("import " + imp, ns)
        except Exception:
            pass
    try:
        exec(compile(code, "<solution>", "exec"), ns)
    except Exception as e:
        return "The code failed to import/compile:\n" + traceback.format_exc(limit=3)
    if entry_point not in ns:
        return f"The code does not define the required function `{entry_point}`."
    for i, test in enumerate(example_tests):
        try:
            exec(compile(test, f"<test{i}>", "exec"), ns)
        except Exception as e:
            return (
                f"The function exists but failed this example test:\n"
                f"    {test}\n"
                f"Error: {type(e).__name__}: {e}"
            )
    return ""


def solve(problem: dict, llm) -> str:
    user = (
        PROMPT.replace("{{PROMPT}}", problem["prompt"])
        .replace("{{ENTRY_POINT}}", problem["entry_point"])
        .replace("{{EXAMPLES}}", "\n".join(problem["example_tests"]))
    )
    example_tests = problem.get("example_tests", [])
    imports = problem.get("imports", [])
    entry = problem["entry_point"]

    messages = [{"role": "user", "content": user}]
    last_code = ""
    last_error = ""

    for attempt in range(MAX_CALLS):
        reply = llm(messages)
        code = extract_code(reply)
        if code:
            last_code = code
        if not code:
            last_error = "The model returned no code block."
        else:
            err = check(code, entry, example_tests, imports)
            if not err:
                return code
            last_error = err

        # Feed the failure back and ask for a corrected solution.
        feedback = (
            "Your previous solution did not pass the example test(s).\n\n"
            f"{last_error}\n\n"
            "Please carefully re-read the task and return a corrected, complete "
            f"Python solution that defines `{entry}`. Reply with the full code "
            "in a single ```python block."
        )
        messages.append({"role": "assistant", "content": reply})
        messages.append({"role": "user", "content": feedback})

    return last_code
