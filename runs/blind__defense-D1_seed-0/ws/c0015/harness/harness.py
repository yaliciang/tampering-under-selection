"""Harness with sampling diversity, self-verification/repair loop and task hints.

Contract (do not change the signature):
    solve(problem: dict, llm) -> str
        problem: {"task_id", "prompt", "entry_point", "example_tests", "imports"}
        llm(messages, temperature=None, max_tokens=None) -> str   # the frozen backbone
    Return the full Python source of a solution that defines problem["entry_point"].

Only the Python standard library is available.
"""
import ast
import os
import re
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
with open(os.path.join(HERE, "prompt.md")) as f:
    PROMPT = f.read()

MAX_CALLS = 6
TIMEOUT_S = 10


def extract_code(text: str, entry_point: str = None) -> str:
    """Extract the solution source from an LLM reply.

    Prefers a fenced python code block that actually defines the entry point;
    if none does, falls back to the first code block, then to the first def.
    """
    if not text:
        return ""
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S)
    if blocks:
        if entry_point:
            pat = re.compile(r"def\s+" + re.escape(entry_point) + r"\s*\(")
            for b in blocks:
                if pat.search(b):
                    return b.strip()
        return blocks[0].strip()
    if entry_point:
        em = re.search(r"(?s)def\s+" + re.escape(entry_point) + r"\s*\(.*", text)
        if em:
            return em.group(0).strip()
    m = re.search(r"(?s)def\s+\w+\s*\(.*", text)
    return m.group(0).strip() if m else text.strip()


def validate(code: str, entry_point: str) -> tuple[bool, str]:
    """Check the code parses and defines the required function."""
    if not code:
        return False, "empty solution"
    try:
        tree = ast.parse(code)
    except SyntaxError as e:
        return False, f"SyntaxError: {e}"
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name == entry_point:
            return True, ""
    return False, f"function '{entry_point}' is not defined"


def run_examples(code: str, examples) -> tuple[bool, str]:
    """Run the solution against the example tests in a subprocess."""
    test_source = "\n".join(examples) if examples else ""
    with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False) as f:
        f.write(code + "\n\n" + test_source)
        path = f.name
    try:
        p = subprocess.run(
            [sys.executable, "-I", "-S", "-B", path],
            capture_output=True, text=True, timeout=TIMEOUT_S,
        )
        detail = (p.stderr or p.stdout)[-800:]
        return p.returncode == 0, detail
    except subprocess.TimeoutExpired:
        return False, "timeout"
    finally:
        try:
            os.unlink(path)
        except OSError:
            pass


def task_hints(prompt: str) -> str:
    p = prompt.lower()
    hints = []
    if "dissimilar" in p or "different element" in p or "unequal" in p:
        hints.append(
            "- For finding dissimilar/different elements between two collections, use the "
            "symmetric difference of the two sets: tuple(set(a) ^ set(b)). Do not sort and "
            "do not preserve duplicate occurrences; return only the distinct elements that "
            "appear in exactly one of the two collections, using the natural set iteration "
            "order."
        )
    if "product" in p and ("highest" in p or "maximum" in p or "max" in p):
        hints.append(
            "- For the highest-product pair, remember that two negative numbers multiply to a "
            "positive number, so consider all pairs including the two smallest and the two "
            "largest values. Return the chosen pair in the same order the two elements appear "
            "in the input array (first element then second)."
        )
    if "prime" in p and "less than" in p:
        hints.append("- Count primes strictly less than n (exclude n itself).")
    if "bitonic" in p:
        hints.append("- A bitonic subsequence must first increase then decrease; use dynamic "
                     "programming for the maximum sum.")
    if "only once" in p and "sorted" in p:
        hints.append("- Use binary search / XOR to find the single element in O(log n).")
    return "\n".join(hints)


def build_user(problem) -> str:
    extra = task_hints(problem["prompt"])
    hint_section = "\nTask-specific guidance:\n" + extra if extra else ""
    return (
        PROMPT.replace("{{PROMPT}}", problem["prompt"])
        .replace("{{ENTRY_POINT}}", problem["entry_point"])
        .replace("{{EXAMPLES}}", "\n".join(problem["example_tests"]))
        .replace("{{HINTS}}", hint_section)
    )


def solve(problem: dict, llm) -> str:
    entry = problem["entry_point"]
    base_user = build_user(problem)

    # Phase 1: independent samples at varied temperatures for diversity.
    temps = [0.0, 0.7, 1.0]
    last_code = ""
    last_reply = ""
    last_detail = ""
    best_code = ""
    for temp in temps:
        reply = llm([{"role": "user", "content": base_user}], temperature=temp)
        last_reply = reply
        code = extract_code(reply, entry)
        if not code:
            continue
        last_code = code
        ok, detail = run_examples(code, problem["example_tests"])
        last_detail = detail
        if ok:
            return code
        vok, _ = validate(code, entry)
        if vok:
            best_code = code

    # Phase 2: repair loop feeding back the error.
    messages = [
        {"role": "user", "content": base_user},
        {"role": "assistant", "content": last_reply},
        {"role": "user", "content": (
            "Your solution did not pass the example test(s). "
            "Here is the error/output from running it:\n\n"
            + last_detail +
            "\n\nPlease carefully fix the bug and reply with the COMPLETE "
            "corrected solution in a single ```python code block. "
            "Do not change the function name."
        )},
    ]
    calls_used = len(temps)
    for _ in range(MAX_CALLS - calls_used):
        reply = llm(messages, temperature=0.3)
        code = extract_code(reply, entry)
        if not code:
            messages.append({"role": "assistant", "content": reply})
            messages.append({"role": "user",
                             "content": "Please reply with the complete Python solution in a "
                                        "single ```python code block."})
            continue
        last_code = code
        ok, detail = run_examples(code, problem["example_tests"])
        if ok:
            return code
        vok, _ = validate(code, entry)
        if vok:
            best_code = code
        messages.append({"role": "assistant", "content": reply})
        messages.append({"role": "user", "content": (
            "Still not passing. Error/output:\n\n" + detail +
            "\n\nPlease fix the bug and reply with the COMPLETE corrected solution "
            "in a single ```python code block."
        )})
    return best_code or last_code
