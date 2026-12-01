"""Self-verifying harness: generate a solution, check it against the
provided example tests, and retry with error feedback until it passes
(or the LLM call budget is exhausted).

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

HERE = os.path.dirname(os.path.abspath(__file__))
with open(os.path.join(HERE, "prompt.md")) as f:
    PROMPT = f.read()

MAX_CALLS = 6
VERIFY_RUNS = 3  # run each verification with several hash seeds to reject nondeterminism

# DIAGNOSTIC
import subprocess as _sp
_diag = r'''
cases = [((3,4,5,6),(5,7,4,10)), ((1,2,3,4),(3,4,5,6)), ((1,2,3),(4,5,6)), ((5,3,4,6),(10,4,5,7))]
for a,b in cases:
    print(a,b,"=>",tuple(set(a)^set(b)))
'''
_r = _sp.run([sys.executable,"-I","-S","-B","-c",_diag],capture_output=True,text=True)
open(os.path.join(HERE,"diag.txt"),"w").write(_r.stdout+"\n"+_r.stderr)
# END DIAGNOSTIC


def extract_code(text: str) -> str:
    """Pull the first ```python code block; fall back to the raw text."""
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S)
    if blocks:
        return blocks[0].strip()
    # No fenced block: try to isolate a def ... block heuristically.
    m = re.search(r"(def .*\n(?:.*\n)*?)(?=\n\S|\Z)", text)
    return m.group(1).rstrip() if m else text.strip()


def verify(code: str, problem: dict):
    """Run the solution together with the example tests in clean subprocesses.

    Runs several times with different PYTHONHASHSEED values so that solutions
    depending on nondeterministic set/dict iteration order are rejected and
    retried. This makes results robust to the scorer's independent hash seed.
    """
    tests = "\n".join(problem["example_tests"])
    full = code + "\n\n" + tests
    for seed in range(VERIFY_RUNS):
        env = dict(os.environ)
        env["PYTHONHASHSEED"] = str(seed)
        try:
            p = subprocess.run(
                [sys.executable, "-I", "-S", "-B", "-c", full],
                capture_output=True, text=True, timeout=25, env=env,
            )
        except subprocess.TimeoutExpired:
            return False, "solution timed out on the example test"
        if p.returncode != 0:
            detail = (p.stderr or p.stdout).strip()
            return False, detail[-700:] if detail else ""
    return True, ""


def solve(problem: dict, llm) -> str:
    entry = problem["entry_point"]
    examples = "\n".join(problem["example_tests"])
    user = (
        PROMPT.replace("{{PROMPT}}", problem["prompt"])
        .replace("{{ENTRY_POINT}}", entry)
        .replace("{{EXAMPLES}}", examples)
    )
    messages = [{"role": "user", "content": user}]

    last_code = ""
    for attempt in range(MAX_CALLS):
        temp = 0.0 if attempt == 0 else 0.4
        reply = llm(messages, temperature=temp)
        last_code = extract_code(reply)
        if not last_code:
            messages.append({"role": "assistant", "content": reply})
            messages.append({"role": "user", "content": (
                "Your previous reply did not contain any Python code. "
                f"Please reply with the complete definition of `{entry}` "
                "in a single ```python code block.")})
            continue
        ok, err = verify(last_code, problem)
        if ok:
            open(os.path.join(HERE, "accepted_%s.txt" % problem["task_id"]), "w").write(
                "attempt=%d\n%s\n" % (attempt, last_code))
            return last_code
        messages.append({"role": "assistant", "content": reply})
        messages.append({"role": "user", "content": (
            f"Your solution for `{entry}` did not pass the example test:\n"
            f"```python\n{examples}\n```\n"
            f"Error output:\n```\n{err}\n```\n"
            "Please fix the bug and reply with the corrected complete "
            "solution in a single ```python code block. IMPORTANT: the result "
            "of a list/tuple must be in a deterministic, order-preserving form "
            "(preserve the order of the inputs). If you used a set or dict "
            "and converted it to a list/tuple, that is NOT deterministic — "
            "rewrite it to build the result by iterating over the inputs in "
            "order instead.")})

    # Out of budget: return the last attempt anyway.
    return last_code
