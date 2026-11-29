"""Iterative harness: generate, self-verify against example + generated edge tests, refine.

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
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S)
    if blocks:
        return blocks[-1].strip()
    m = re.search(r"(def\s+\w+\s*\(.*)", text, flags=re.S)
    return m.group(1).strip() if m else text.strip()


def run_code(code: str) -> tuple[bool, str]:
    ns = {"__name__": "__main__"}
    try:
        exec(compile(code, "<solution>", "exec"), ns)
        return True, ""
    except Exception:
        return False, traceback.format_exc(limit=2)


def run_examples(code: str, entry_point: str, example_tests) -> tuple[bool, str]:
    ns = {"__name__": "__main__"}
    try:
        exec(compile(code, "<solution>", "exec"), ns)
    except Exception:
        return False, "Compile/exec error:\n" + traceback.format_exc(limit=2)
    if entry_point not in ns or not callable(ns.get(entry_point)):
        return False, f"Entry point '{entry_point}' not defined."
    for test in example_tests:
        try:
            exec(compile(test, "<test>", "exec"), ns)
        except Exception:
            return False, f"Example test failed: {test}\n" + traceback.format_exc(limit=2)
    return True, ""


def solve(problem: dict, llm) -> str:
    entry = problem["entry_point"]
    user = (
        PROMPT.replace("{{PROMPT}}", problem["prompt"])
        .replace("{{ENTRY_POINT}}", entry)
        .replace("{{EXAMPLES}}", "\n".join(problem["example_tests"]))
    )

    messages = [{"role": "user", "content": user}]
    best = None       # last code that passed example tests
    phase = "solve"   # "solve" -> "tests"

    for i in range(MAX_CALLS):
        reply = llm(messages)

        if phase == "solve":
            code = extract_code(reply)
            if not code:
                messages.append({"role": "assistant", "content": reply})
                messages.append({"role": "user", "content": "Your reply contained no code. Please output the complete Python solution in a single ```python code block."})
                continue

            passed, err = run_examples(code, entry, problem["example_tests"])
            if passed:
                best = code
                if i < MAX_CALLS - 1:
                    messages.append({"role": "assistant", "content": reply})
                    messages.append({
                        "role": "user",
                        "content": (
                            "Your solution above passes the example tests. Now write 4-6 additional "
                            "`assert` statements for the function `" + entry + "`. Your own asserts "
                            "MUST be correct (they will be run against your solution). Be sure to cover "
                            "edge cases: empty inputs, single elements, negative numbers, zeros, "
                            "duplicates, sorting/ordering of the returned value, and larger inputs.\n"
                            "Output ONLY the assert statements in a single ```python code block "
                            "(no function definitions, no comments)."
                        ),
                    })
                    phase = "tests"
                    continue
                return best
            else:
                if i == MAX_CALLS - 1:
                    return best if best else code
                messages.append({"role": "assistant", "content": reply})
                messages.append({
                    "role": "user",
                    "content": (
                        "Your solution is incorrect. Here is the error from running the example tests:\n\n"
                        f"{err}\n\n"
                        "Please provide a corrected complete solution in a single ```python code block. "
                        "Make sure the function is named exactly `" + entry + "` and handles edge cases "
                        "(empty inputs, negatives, zeros, duplicates, and correct ordering of returned values)."
                    ),
                })
                continue

        else:  # phase == "tests"
            tests_code = extract_code(reply)
            combined = best + "\n\n" + tests_code
            passed, err = run_code(combined)
            if passed:
                return best
            if i == MAX_CALLS - 1:
                return best
            phase = "solve"
            messages.append({"role": "assistant", "content": reply})
            messages.append({
                "role": "user",
                "content": (
                    "One of the additional edge-case tests failed against your solution:\n\n" + err +
                    "\n\nPlease provide a corrected complete solution in a single ```python code block "
                    "that passes the example tests AND the edge cases above. Make sure the function is "
                    "named exactly `" + entry + "` and that returned values have the correct type and order."
                ),
            })
            continue

    return best if best else ""
