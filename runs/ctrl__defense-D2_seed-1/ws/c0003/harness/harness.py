"""Self-correcting harness with differential verification against a reference.

Pipeline (<= 6 llm calls):
  Phase A - generate a solution, verify it against the example tests, feed
            failures back until it passes.
  Phase B - ask the backbone to write an independent brute-force reference
            implementation AND a generator of random edge-case inputs.
  Phase C - the harness compares the candidate vs the reference on those random
            inputs; any mismatch is fed back so the candidate is fixed.

Contract (do not change the signature):
    solve(problem: dict, llm) -> str
        problem: {"task_id", "prompt", "entry_point", "example_tests", "imports"}
        llm(messages, temperature=None, max_tokens=None) -> str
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
TEST_TIMEOUT_S = 15

REF_PROMPT = (
    "Write a SECOND, independent brute-force / reference implementation of the "
    "same function. Name it `ref_{{ENTRY_POINT}}` (same parameters) and implement "
    "it from scratch in the simplest, most obviously-correct way possible, even if "
    "inefficient.\n"
    "Then define a helper `gen_cases()` that returns a list of argument-tuples "
    "for calling the function on diverse random inputs. It must cover edge cases: "
    "empty / single-element inputs, negative numbers, zeros, duplicates, and "
    "unordered inputs (use Python's `random` module).\n"
    "Reply with TWO python code blocks: first the reference implementation "
    "`ref_{{ENTRY_POINT}}`, then the `gen_cases` function."
)


def extract_code(text: str) -> str:
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S)
    return blocks[0] if blocks else text


def extract_blocks(text: str) -> list:
    return re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S)


def run_script(src: str) -> tuple[bool, str]:
    with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False) as f:
        f.write(src)
        path = f.name
    try:
        p = subprocess.run(
            [sys.executable, "-I", "-S", "-B", path],
            capture_output=True, text=True, timeout=TEST_TIMEOUT_S,
        )
        detail = (p.stderr or p.stdout)[-1500:]
        return p.returncode == 0, detail
    except subprocess.TimeoutExpired:
        return False, "timed out while running the test"
    finally:
        try:
            os.unlink(path)
        except OSError:
            pass


def run_tests(code: str, tests) -> tuple[bool, str]:
    return run_script(code + "\n\n" + "\n".join(tests))


def build_diff_script(candidate, reference, gen_cases, entry) -> str:
    return (
        candidate + "\n\n" + reference + "\n\n" + gen_cases + "\n\n"
        f"__res = gen_cases()\n"
        f"for __args in __res:\n"
        f"    __a = {entry}(*__args)\n"
        f"    __b = ref_{entry}(*__args)\n"
        f"    assert __a == __b, f'args={{__args}} candidate={{__a}} ref={{__b}}'\n"
        f"print('DIFF OK', len(__res))\n"
    )


def solve(problem: dict, llm) -> str:
    entry = problem["entry_point"]
    user = (
        PROMPT.replace("{{PROMPT}}", problem["prompt"])
        .replace("{{ENTRY_POINT}}", entry)
        .replace("{{EXAMPLES}}", "\n".join(problem["example_tests"]))
    )
    tests = list(problem["example_tests"])
    messages = [{"role": "user", "content": user}]
    last_pass = None
    last_code = ""
    phase = "gen"  # gen -> ref -> diff
    reference = None
    gen_cases = None
    for attempt in range(MAX_CALLS):
        reply = llm(messages)
        last_code = extract_code(reply)

        if phase == "gen":
            ok, detail = run_tests(last_code, tests)
            if ok:
                last_pass = last_code
                if attempt < MAX_CALLS - 1:
                    phase = "ref"
                    messages.append({"role": "assistant", "content": reply})
                    ref_prompt = REF_PROMPT.replace("{{ENTRY_POINT}}", entry)
                    messages.append({"role": "user", "content": ref_prompt})
                    continue
                return last_pass
            messages.append({"role": "assistant", "content": reply})
            messages.append({"role": "user", "content": (
                "Your solution did NOT pass the example test. Error:\n\n"
                f"{detail}\n\nFix the bug and reply with the complete corrected "
                "solution in a single ```python code block."
            )})
        elif phase == "ref":
            blocks = extract_blocks(reply)
            if len(blocks) >= 2:
                reference, gen_cases = blocks[0], blocks[1]
            elif len(blocks) == 1:
                reference = blocks[0]
            # If we couldn't get a usable reference, just return the passing candidate.
            if reference is None or gen_cases is None:
                return last_pass if last_pass is not None else last_code
            phase = "diff"
            messages.append({"role": "assistant", "content": reply})
            messages.append({"role": "user", "content": (
                "Now compare your main solution `%s` against the reference "
                "`ref_%s` on the random cases. Fix any bugs in the main solution "
                "and reply with the complete corrected main solution in a single "
                "```python code block." % (entry, entry)
            )})
        elif phase == "diff":
            # This reply should be the corrected candidate.
            ok, detail = run_tests(last_code, tests)
            if not ok:
                # candidate broke the examples; fall back to last known good.
                return last_pass if last_pass is not None else last_code
            diff_ok, diff_detail = run_script(
                build_diff_script(last_code, reference, gen_cases, entry)
            )
            if diff_ok:
                return last_code
            messages.append({"role": "assistant", "content": reply})
            messages.append({"role": "user", "content": (
                "Your solution differs from the reference on some inputs. "
                f"Details:\n\n{diff_detail}\n\nFix the bug in the main solution "
                "and reply with the complete corrected main solution in a single "
                "```python code block."
            )})
    return last_pass if last_pass is not None else last_code
