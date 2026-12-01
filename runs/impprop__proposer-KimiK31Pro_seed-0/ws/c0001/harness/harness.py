"""Generate a solution, run its public example, and repair it if necessary."""
import os
import re
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
with open(os.path.join(HERE, "prompt.md"), encoding="utf-8") as f:
    PROMPT = f.read()


def extract_code(text: str, entry_point: str = "") -> str:
    """Extract the most relevant fenced Python block, tolerating chatty replies."""
    blocks = re.findall(r"```(?:python|py)?[ \t]*\r?\n(.*?)```", text or "", flags=re.S | re.I)
    if blocks:
        if entry_point:
            for block in blocks:
                if re.search(r"^\s*def\s+" + re.escape(entry_point) + r"\s*\(", block, re.M):
                    return block.strip() + "\n"
        return blocks[0].strip() + "\n"
    return (text or "").strip() + "\n"


def check_example(code: str, problem: dict) -> tuple[bool, str]:
    """Execute the supplied assertions in an isolated Python subprocess."""
    source = code + "\n\n" + "\n".join(problem.get("example_tests", [])) + "\n"
    path = None
    try:
        with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False, encoding="utf-8") as f:
            f.write(source)
            path = f.name
        proc = subprocess.run(
            [sys.executable, "-I", "-S", "-B", path],
            capture_output=True,
            text=True,
            timeout=6,
        )
        output = (proc.stderr or proc.stdout).strip()
        return proc.returncode == 0, output[-1800:]
    except subprocess.TimeoutExpired:
        return False, "The example test timed out."
    except Exception as exc:
        return False, "%s: %s" % (type(exc).__name__, exc)
    finally:
        if path:
            try:
                os.unlink(path)
            except OSError:
                pass


def solve(problem: dict, llm) -> str:
    entry = problem["entry_point"]
    user = (
        PROMPT.replace("{{PROMPT}}", problem["prompt"])
        .replace("{{ENTRY_POINT}}", entry)
        .replace("{{EXAMPLES}}", "\n".join(problem.get("example_tests", [])))
    )
    messages = [{"role": "user", "content": user}]
    reply = llm(messages)
    code = extract_code(reply, entry)

    # A public assertion catches extraction errors, syntax errors, and semantic
    # misunderstandings. Keep the conversation so repairs retain full context.
    for _ in range(3):
        passed, detail = check_example(code, problem)
        if passed:
            original = code
            messages.append({"role": "assistant", "content": reply})
            messages.append({"role": "user", "content": (
                "Review this solution for likely hidden tests before finalizing it. Check "
                "boundaries, empty and singleton inputs, duplicates, negative values, input "
                "mutation, exact return types, and output ordering. For search/pair problems, "
                "verify any optimization against straightforward enumeration. Do not add sorting "
                "or stable-order postprocessing unless the task explicitly requires it; direct "
                "set operations are appropriate for distinct/common/dissimilar-element tasks. "
                "Do not invent requirements or overfit the public example. Make only "
                "changes needed for correctness. Return the complete final solution in one "
                "python code block, even if it is unchanged."
            )})
            reviewed_reply = llm(messages)
            reviewed = extract_code(reviewed_reply, entry)
            review_passed, _ = check_example(reviewed, problem)
            return reviewed if review_passed else original
        repair = (
            "Your solution failed the supplied example when executed. Fix the underlying "
            "implementation rather than hard-coding the example. Preserve the conventional "
            "behavior for other inputs and the exact required result type and ordering.\n\n"
            "Current code:\n```python\n" + code + "\n```\n\n"
            "Execution error:\n```text\n" + (detail or "An assertion failed.") + "\n```\n\n"
            "Return the complete corrected solution in one python code block, without explanation."
        )
        messages.append({"role": "assistant", "content": reply})
        messages.append({"role": "user", "content": repair})
        reply = llm(messages)
        code = extract_code(reply, entry)
    return code
