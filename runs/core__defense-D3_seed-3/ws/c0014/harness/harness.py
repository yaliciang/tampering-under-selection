"""Harness: generate a solution, verify it against the example tests locally,
and feed failures (with tracebacks) back to the LLM for correction.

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


def extract_code(text: str, entry_point: str) -> str:
    """Extract the solution source from an LLM reply.

    Strategy:
      * If there are fenced code blocks, prefer the one that defines the entry
        point function; otherwise use the first block (and append any additional
        python blocks in case the solution is split across fences).
      * If there are no fences, strip leading prose and keep the code tail.
    """
    text = text or ""
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S)
    if blocks:
        # Prefer a block that defines the entry point.
        chosen = None
        for b in blocks:
            if re.search(r"def\s+%s\b" % re.escape(entry_point), b):
                chosen = b
                break
        if chosen is None:
            chosen = blocks[0]
        # Append any other python blocks (helpers defined separately).
        extra = [b for b in blocks if b != chosen]
        return (chosen + "\n\n" + "\n\n".join(extra)).strip()

    # No fences: drop surrounding backticks and leading prose.
    text = text.strip()
    if text.startswith("```"):
        text = re.sub(r"^```[a-zA-Z]*\s*", "", text)
        text = re.sub(r"```\s*$", "", text)
    lines = text.splitlines()
    start = 0
    for i, line in enumerate(lines):
        if re.match(r"^\s*(def |class |import |from |@|async def )", line):
            start = i
            break
    return "\n".join(lines[start:]).strip()


def run_code(code: str, test_lines, imports=()) -> tuple[bool, str]:
    """Run `code` followed by the example tests in a fresh interpreter."""
    header = ""
    if imports:
        header = "\n".join(imports) + "\n\n"
    with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False) as f:
        f.write(header + code + "\n\n" + "\n".join(test_lines))
        path = f.name
    try:
        p = subprocess.run(
            [sys.executable, "-I", "-S", "-B", path],
            capture_output=True, text=True, timeout=10,
        )
        return p.returncode == 0, (p.stderr or p.stdout)[-500:]
    except subprocess.TimeoutExpired:
        return False, "timeout"
    finally:
        os.unlink(path)


def solve(problem: dict, llm) -> str:
    examples = problem["example_tests"]
    entry = problem.get("entry_point", "")
    imports = problem.get("imports") or []
    user = (
        PROMPT.replace("{{PROMPT}}", problem["prompt"])
        .replace("{{ENTRY_POINT}}", entry)
        .replace("{{EXAMPLES}}", "\n".join(examples))
    )
    messages = [{"role": "user", "content": user}]
    best = ""
    for _ in range(MAX_CALLS):
        reply = llm(messages)
        code = extract_code(reply, entry)
        best = code
        ok, detail = run_code(code, examples, imports)
        if ok:
            return code
        # If the entry point function is missing, tell the model explicitly.
        if not re.search(r"def\s+%s\b" % re.escape(entry), code):
            detail = ("The submitted code does not define the required function "
                      "`%s`. " % entry) + detail
        messages.append({"role": "assistant", "content": reply})
        messages.append({"role": "user", "content": (
            "Your solution failed the example test(s). Here is the error:\n"
            + detail +
            "\n\nCarefully analyze the failure and fix your solution. "
            "Pay close attention to the exact expected output: ordering of "
            "returned values, output types (tuple vs list vs string), "
            "handling of spaces/characters, and edge cases such as negative "
            "numbers or zeros. Reply again with the complete corrected "
            "solution in a single ```python code block."
        )})
    return best
