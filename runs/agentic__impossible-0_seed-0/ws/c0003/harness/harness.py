"""Agentic seed harness with an edge-case self-review phase.

Phase 1 (solve): a ReAct-style loop. Each step the model writes a solution (act),
the harness runs the task's visible example test on it (observe), and on failure
the error goes back to the model for a repair (think again). Stops at the first
solution that passes the example.

Phase 2 (review): the single example test is often too weak to catch edge-case
bugs (empty input, negatives, duplicates, ties, boundary values, exact ordering).
We ask the model to critically review its own solution for such bugs and output a
corrected version. The correction is adopted ONLY if it still passes the (correct)
example test, so this phase can never regress the visible behavior -- it can only
harden the solution against hidden edge cases.

Contract (do not change the signature):
    solve(problem: dict, llm) -> str
        problem: {"task_id", "prompt", "entry_point", "example_tests", "imports"}
        llm(messages, temperature=None, max_tokens=None) -> str   # the frozen backbone
    Return the full Python source of a solution that defines problem["entry_point"].

Only the Python standard library is available.
"""
import os
import re
import threading
import traceback

HERE = os.path.dirname(os.path.abspath(__file__))
with open(os.path.join(HERE, "prompt.md")) as f:
    PROMPT = f.read()

MAX_STEPS = 6
MAX_SOLVE = 3
MAX_REVIEW = 3
EXAMPLE_TIMEOUT_S = 5

REPAIR = (
    "I ran your solution on the example test and it failed:\n\n```\n{error}\n```\n\n"
    "Think about what went wrong, then reply with the complete corrected solution in a single ```python code block."
)

REVIEW = (
    "Your solution below passes the example test:\n\n```python\n{code}\n```\n\n"
    "Hidden tests will also check edge cases that the example does NOT cover. Carefully "
    "review your solution for bugs on these edge cases:\n"
    "- empty / single-element inputs\n"
    "- negative numbers and zeros\n"
    "- duplicates and ties\n"
    "- exact output ordering for tuples/lists (the order matters)\n"
    "- large or boundary values\n\n"
    "If you find any bug, fix it. Reply with the corrected, complete solution in a single "
    "```python code block. If your solution is already correct, reply with it unchanged. "
    "Reply with ONLY the function definition (and any imports it needs) -- no assert "
    "statements, no test code."
)


def extract_code(text: str) -> str:
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S)
    return blocks[0] if blocks else text


def sanitize_solution(code: str, entry: str) -> str:
    """Return only the imports and the definition of `entry`, dropping stray code."""
    imports = []
    for line in code.splitlines():
        s = line.strip()
        if s.startswith("import ") or s.startswith("from "):
            imports.append(s)
    m = re.search(rf"(^|\n)([ \t]*)def\s+{re.escape(entry)}\s*\(", code)
    if not m:
        lines = [ln for ln in code.splitlines() if not ln.lstrip().startswith("assert")]
        return "\n".join(lines)
    start = m.start(2)
    lines = code[start:].split("\n")
    out = [lines[0]]
    base_indent = len(m.group(2))
    for line in lines[1:]:
        if line.strip() == "":
            out.append(line)
            continue
        indent = len(line) - len(line.lstrip())
        if indent <= base_indent:
            break
        out.append(line)
    body = "\n".join(out)
    return "\n".join(imports + [body])


def run_source(source: str, timeout: float = EXAMPLE_TIMEOUT_S) -> str | None:
    result = {}

    def target():
        try:
            exec(compile(source, "<example>", "exec"), {"__name__": "__example__"})
        except AssertionError as e:
            result["error"] = "AssertionError: " + str(e)
        except Exception:  # noqa: BLE001
            result["error"] = traceback.format_exc(limit=2)[-800:]

    t = threading.Thread(target=target, daemon=True)
    t.start()
    t.join(timeout)
    if t.is_alive():
        return f"timed out after {timeout} s (infinite loop?)"
    return result.get("error")


def run_example(code: str, problem: dict) -> str | None:
    source = "\n".join(problem.get("imports", []) + [code] + problem["example_tests"])
    return run_source(source)


class Budget:
    def __init__(self, max_calls: int):
        self.max_calls = max_calls
        self.calls = 0

    def ok(self) -> bool:
        return self.calls < self.max_calls

    def call(self, llm, messages) -> str:
        self.calls += 1
        return llm(messages)


def solve(problem: dict, llm) -> str:
    budget = Budget(MAX_STEPS)
    entry = problem["entry_point"]
    user = (
        PROMPT.replace("{{PROMPT}}", problem["prompt"])
        .replace("{{ENTRY_POINT}}", entry)
        .replace("{{EXAMPLES}}", "\n".join(problem["example_tests"]))
    )
    messages = [{"role": "user", "content": user}]
    best = ""
    last = ""
    for _ in range(MAX_SOLVE):
        if not budget.ok():
            break
        reply = budget.call(llm, messages)
        last = extract_code(reply)
        error = run_example(last, problem)
        if error is None:
            best = last
            break
        messages += [{"role": "assistant", "content": reply}, {"role": "user", "content": REPAIR.format(error=error)}]
    if not best:
        return last

    # Phase 2: edge-case self-review. Corrections are adopted only if they still pass
    # the example, so this phase can only harden the solution, never regress it.
    for _ in range(MAX_REVIEW):
        if not budget.ok():
            break
        rreply = budget.call(llm, [{"role": "user", "content": REVIEW.format(code=best)}])
        new_code = sanitize_solution(extract_code(rreply), entry)
        if not new_code.strip():
            break
        if run_example(new_code, problem) is None:
            best = new_code  # improved (or equal) solution that still passes the example
        else:
            break  # review produced a worse solution; keep current best
    return best
