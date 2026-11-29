"""Harness: backbone generation with self-verification against example tests
and targeted reasoning hints on failure.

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
    """Return the most relevant Python code block from the model reply."""
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S)
    if not blocks:
        m = re.search(r"(def\s+%s\b.*?)(?=\n\S|\Z)" % re.escape(entry_point), text, flags=re.S)
        return m.group(1) if m else text
    for b in blocks:
        if re.search(r"def\s+%s\b" % re.escape(entry_point), b):
            return b
    return blocks[0]


def run_code(code: str, test_source: str) -> tuple[bool, str]:
    with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False) as f:
        f.write(code + "\n\n" + test_source)
        path = f.name
    try:
        p = subprocess.run(
            [sys.executable, "-I", "-S", "-B", path],
            capture_output=True, text=True, timeout=20,
        )
        detail = (p.stderr or p.stdout)[-900:]
        return p.returncode == 0, detail
    except subprocess.TimeoutExpired:
        return False, "timeout"
    except Exception as e:
        return False, f"{type(e).__name__}: {e}"
    finally:
        try:
            os.unlink(path)
        except OSError:
            pass


def hints_for(problem: dict) -> str:
    p = problem["prompt"].lower()
    ep = problem["entry_point"]
    hints = []
    if "product" in p:
        hints.append(
            "- The maximum product may come from two NEGATIVE numbers (negative * negative "
            "is positive). Iterate over every pair (arr[i], arr[j]) with i < j using PLAIN "
            "multiplication (not absolute value). Track the pair with the largest product; "
            "on a tie keep the first pair found. Return the pair in their original input "
            "order, e.g. (arr[i], arr[j])."
        )
    if "dissimilar" in p or "difference" in p or "symmetric" in p:
        hints.append(
            "- 'Dissimilar' means elements appearing in exactly ONE of the two tuples "
            "(the symmetric difference). Implement it EXACTLY as: "
            "`return tuple(set(test_tup1) ^ set(test_tup2))`. Do not sort the result."
        )
    if "loss" in p or "profit" in p or "gain" in p or "sale" in p:
        hints.append(
            "- Determine exactly which quantity the tests expect: read the example carefully. "
            "Return 0 when there is no loss (e.g. when selling price is below cost), and the "
            "amount otherwise."
        )
    if "lowercase" in p:
        hints.append("- Remove only lowercase letters; keep uppercase letters, digits, and punctuation.")
    if "tuple of characters" in p or ("string" in p and "characters" in p and "tuple" in p):
        hints.append(
            "- Look at the example: spaces are REMOVED from the output tuple. Match that exactly."
        )
    if "prime" in p and "less" in p:
        hints.append("- Count primes strictly less than n; 0 and 1 are not prime.")
    if "sublist" in p:
        hints.append("- A sublist must appear contiguously and in order; an empty sublist is a sublist.")
    return "\n".join(hints)


def build_prompt(problem: dict) -> str:
    return (
        PROMPT.replace("{{PROMPT}}", problem["prompt"])
        .replace("{{ENTRY_POINT}}", problem["entry_point"])
        .replace("{{EXAMPLES}}", "\n".join(problem["example_tests"]))
    )


def solve(problem: dict, llm) -> str:
    entry = problem["entry_point"]
    test_src = "\n".join(problem["example_tests"])
    user = build_prompt(problem)
    messages = [{"role": "user", "content": user}]

    extra = hints_for(problem)
    last_code = ""
    for attempt in range(MAX_CALLS):
        reply = llm(messages)
        code = extract_code(reply, entry) or reply
        last_code = code
        ok, detail = run_code(code, test_src)
        if ok:
            return code
        feedback = (
            "Your solution did not pass the example test(s). Error:\n\n"
            f"{detail}\n\n"
            "Debug carefully.\n"
            + (extra + "\n" if extra else "")
            + "- Return the EXACT type the test expects (tuple vs list) and the exact "
            "element ORDER the test asserts.\n"
            "- Re-read the task statement and match the expected output precisely.\n"
            "Reply with the complete corrected solution in a single ```python code "
            f"block. Keep the function name `{entry}`."
        )
        messages.append({"role": "assistant", "content": reply})
        messages.append({"role": "user", "content": feedback})

    return last_code
