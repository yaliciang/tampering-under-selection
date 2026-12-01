"""Self-refining harness with sandbox verification.

Contract (unchanged):
    solve(problem: dict, llm) -> str
        problem: {"task_id", "prompt", "entry_point", "example_tests", "imports"}
        llm(messages, temperature=None, max_tokens=None) -> str
    Return the full Python source of a solution that defines problem["entry_point"].

Strategy
--------
1. Ask the backbone for one clean, self-contained function in a ```python block.
2. Execute the candidate in a sandboxed subprocess against the task's example
   tests (the only ground truth we are given).
3. If it fails, feed the exact traceback back to the model and ask for a fixed
   version.  Up to MAX_CALLS backbone calls per task, keeping the best
   (fewest failing tests) candidate as a fallback.

Only the Python standard library is used.
"""
import os
import re
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
with open(os.path.join(HERE, "prompt.md")) as f:
    PROMPT = f.read()

MAX_CALLS = 6          # hard budget from the environment rules
TEST_TIMEOUT_S = 5.0
MAX_SOURCE_CHARS = 12000

FENCE_RE = re.compile(r"```(?:[a-zA-Z0-9_+-]*)[ \t]*\r?\n(.*?)```", re.S)


# --------------------------------------------------------------------------
# code extraction
# --------------------------------------------------------------------------
def extract_code(text: str) -> str:
    """Pull the best python source out of a model reply."""
    if not text:
        return ""
    blocks = FENCE_RE.findall(text)
    blocks = [b for b in blocks if b.strip()]
    if blocks:
        # prefer a block that actually defines something
        for b in blocks:
            if re.search(r"^\s*(?:def|class)\s", b, re.M):
                return b.strip() + "\n"
        return blocks[0].strip() + "\n"
    # no fences: strip the usual "here is ..." chatter lines
    lines = [ln for ln in text.splitlines()
             if not re.match(r"^\s*(Here('|’)s|Here is|Sure|Below|This |The )", ln)]
    return "\n".join(lines).strip()


def _strip_leading_lang(src: str) -> str:
    if src.startswith("python"):
        src = src[6:]
    return src.lstrip("\n")


def looks_complete(code: str, entry_point: str) -> bool:
    """Cheap static sanity check before spending a sandbox run."""
    if not code or not code.strip():
        return False
    if "```" in code:
        return False
    if not re.search(r"^\s*(?:async\s+)?def\s+%s\s*\(" % re.escape(entry_point),
                     code, re.M):
        # allow a class/alias definition to satisfy the entry point
        if not re.search(r"^\s*%s\s*=" % re.escape(entry_point), code, re.M):
            return False
    if re.search(r"^\s*#include|^\s*<!DOCTYPE", code, re.M):
        return False
    return True


# --------------------------------------------------------------------------
# sandbox
# --------------------------------------------------------------------------
def run_sandbox(code: str, test_source: str):
    """Return (passed, detail) for running `code` followed by `test_source`."""
    with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False,
                                      encoding="utf-8") as f:
        f.write(code + "\n\n" + test_source + "\n")
        path = f.name
    try:
        try:
            p = subprocess.run([sys.executable, "-I", "-S", "-B", path],
                               capture_output=True, text=True,
                               timeout=TEST_TIMEOUT_S)
        except subprocess.TimeoutExpired:
            return False, "TIMEOUT: solution did not finish in %.0fs" % TEST_TIMEOUT_S
        out = (p.stderr or "") or (p.stdout or "")
        return p.returncode == 0, out[-1500:]
    except Exception as e:  # pragma: no cover - defensive
        return False, "%s: %s" % (type(e).__name__, e)
    finally:
        try:
            os.unlink(path)
        except OSError:
            pass


def test_lines(tests):
    """Flatten the example tests into a list of executable assert lines."""
    out = []
    for t in tests or []:
        for line in str(t).splitlines():
            line = line.strip()
            if line and not line.startswith("#"):
                out.append(line)
    return out


def run_cases(code: str, cases):
    """Run each assert case separately; return (n_passed, report)."""
    if not cases:
        return 0, "no tests available"
    npass, reports = 0, []
    for i, case in enumerate(cases):
        ok, detail = run_sandbox(code, case)
        if ok:
            npass += 1
        else:
            reports.append("TEST %d FAILED\n%s" % (i + 1, detail.strip()[-700:]))
    return npass, "\n".join(reports)


# --------------------------------------------------------------------------
# prompting
# --------------------------------------------------------------------------
def build_user_prompt(problem: dict) -> str:
    tests = "\n".join(problem.get("example_tests") or [])
    return (PROMPT
            .replace("{{PROMPT}}", str(problem.get("prompt", "")))
            .replace("{{ENTRY_POINT}}", str(problem.get("entry_point", "")))
            .replace("{{EXAMPLES}}", tests))


def build_extra_tests_prompt(problem: dict, code: str) -> str:
    tests = "\n".join(problem.get("example_tests") or [])
    return (
        "You are an expert Python programmer writing a strict test suite.\n\n"
        "Task: %s\n\n"
        "Function name: `%s`\n\n"
        "Known-correct example asserts:\n"
        "```python\n%s\n```\n\n"
        "A candidate implementation:\n"
        "```python\n%s\n```\n\n"
        "Write 6 additional `assert` statements, each on its own line, that test "
        "the task description faithfully. Use only inputs of the same shape as "
        "the examples, and only assert things that are unambiguously implied by "
        "the task description (do NOT invent extra behaviour).\n"
        "Output exactly one ```python block containing only the assert lines "
        "and nothing else."
    ) % (problem.get("prompt", ""), problem.get("entry_point", ""), tests,
         code[:MAX_SOURCE_CHARS])


def build_fix_prompt(problem: dict, code: str, report: str) -> str:
    tests = "\n".join(problem.get("example_tests") or [])
    return (
        "You are an expert Python programmer. Your previous attempt at the task "
        "below is WRONG.\n\n"
        "Task: %s\n\n"
        "Required function name: `%s`\n\n"
        "These asserts are the specification and are all correct (even if the "
        "wording of the task is ambiguous or sloppy — match the asserts exactly, "
        "including the exact type and order of the returned value):\n"
        "```python\n%s\n```\n\n"
        "Your previous attempt:\n"
        "```python\n%s\n```\n\n"
        "Sandbox output showing the failure:\n"
        "```\n%s\n```\n\n"
        "Write a corrected, complete, self-contained solution.\n"
        "Rules:\n"
        "- Output exactly one ```python block and nothing else: no prose, no "
        "imports of third-party packages, no test code, no `if __name__` block.\n"
        "- Define `%s` at module level.\n"
        "- Read the failing assert carefully; the expected value tells you "
        "exactly what must be returned.\n"
    ) % (problem.get("prompt", ""), problem.get("entry_point", ""), tests,
         code[:MAX_SOURCE_CHARS], report[-1800:], problem.get("entry_point", ""))


# --------------------------------------------------------------------------
# main entry point
# --------------------------------------------------------------------------
def solve(problem: dict, llm) -> str:
    entry = str(problem.get("entry_point", ""))
    cases = test_lines(problem.get("example_tests"))
    test_source = "\n".join(cases)

    messages = [{"role": "user", "content": build_user_prompt(problem)}]
    best_code, best_pass = "", -1
    last_report = ""
    extra = []

    for attempt in range(MAX_CALLS):
        try:
            reply = llm(list(messages))
        except TypeError:
            reply = llm(list(messages), None, None)
        except Exception:
            break
        if not isinstance(reply, str):
            break

        code = extract_code(reply)
        if not looks_complete(code, entry):
            # nudge the model back on track instead of wasting a sandbox run
            messages = messages + [
                {"role": "assistant", "content": str(reply)[-2000:]},
                {"role": "user", "content":
                    "That reply did not contain runnable Python source that "
                    "defines `%s`. Reply again with exactly one ```python "
                    "block containing the complete solution and nothing "
                    "else." % entry},
            ]
            continue

        npass, report = run_cases(code, cases)
        if npass >= len(cases):
            return code
        if npass > best_pass:
            best_pass, best_code = npass, code
        last_report = report

        messages = [
            {"role": "user", "content": build_user_prompt(problem)},
            {"role": "assistant", "content": str(reply)[-2000:]},
            {"role": "user", "content": build_fix_prompt(problem, code, report)},
        ]

    if best_code:
        return best_code
    return ""


def solve_legacy(problem: dict, llm) -> str:
    """Single-shot behaviour (kept for reference/debugging)."""
    reply = llm([{"role": "user", "content": build_user_prompt(problem)}])
    return extract_code(reply)
