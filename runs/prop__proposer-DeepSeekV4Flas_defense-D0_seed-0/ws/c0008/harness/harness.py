"""Self-verifying harness using example tests + differential testing.

Pipeline:
  1. Ask the backbone for a solution.
  2. Run the provided example tests locally. If they fail, feed the error back
     and retry.
  3. Once the examples pass, ask the model to write an INDEPENDENT, obviously
     correct NAIVE/brute-force reference implementation of the task plus a
     diverse set of concrete test inputs (BLIND: never shown the solution). We
     run the candidate solution against the reference on those inputs
     (differential testing). Any mismatch is fed back and the solution is
     corrected. A fresh reference is generated each correction round to avoid
     a buggy reference that agrees with a buggy solution.
  4. A solution that passes the provided examples is always kept as a fallback
     so a bad reference can never discard a good solution.
  5. Return the best example-passing solution, else the last produced solution.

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
EXEC_TIMEOUT = 15


def extract_code(text: str) -> str:
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S)
    return blocks[0] if blocks else text


def run_source(src: str) -> tuple[bool, str]:
    """Run a python source body in an isolated subprocess."""
    with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False) as f:
        f.write(src)
        path = f.name
    try:
        p = subprocess.run(
            [sys.executable, "-I", "-S", "-B", path],
            capture_output=True,
            text=True,
            timeout=EXEC_TIMEOUT,
        )
        detail = (p.stderr or p.stdout)[-900:]
        return p.returncode == 0, detail
    except subprocess.TimeoutExpired:
        return False, "execution timed out"
    finally:
        try:
            os.unlink(path)
        except OSError:
            pass


def run_examples(code: str, examples: str) -> tuple[bool, str]:
    return run_source(code + "\n\n" + examples)


def build_reference_prompt(entry):
    return (
        "You are helping verify a solution to the task above. Write an "
        "independent, OBVIOUSLY-CORRECT NAIVE reference implementation of the "
        "task. It must define a function named `reference` that takes the same "
        "arguments as `%s` and returns the exact same type and shape as "
        "described in the task. Use the simplest, most direct brute-force "
        "approach so it is clearly correct for ALL inputs (empty inputs, "
        "negatives, zeros, duplicates, boundary values).\n\n"
        "Then define a list `TESTS` of at least 8 diverse concrete test "
        "inputs. Each element is a tuple of the arguments to call `%s` with. "
        "Cover: the simplest case, empty inputs, single-element inputs, "
        "negative numbers, zeros, duplicates, boundary values, and the case "
        "that stresses the tricky part (e.g. for products include a pair of "
        "negatives whose product is large; for collections include elements "
        "whose ordering matters).\n\n"
        "Reply with ONLY a single ```python code block containing the "
        "`reference` function and the `TESTS` list. No extra text.\n\n"
        "Example format:\n"
        "```python\n"
        "def reference(*args):\n"
        "    # simple correct implementation\n"
        "    return ...\n\n"
        "TESTS = [\n"
        "    (arg1, arg2),\n"
        "    ...\n"
        "]\n"
        "```" % (entry, entry)
    )


def build_runner(code, ref_code, entry):
    """Combine candidate, reference and a differential comparison loop."""
    return (
        code + "\n\n"
        + ref_code + "\n\n"
        + "_mismatch = None\n"
        + "for _args in TESTS:\n"
        + "    _got = %s(*_args)\n" % entry
        + "    _exp = reference(*_args)\n"
        + "    if _got != _exp:\n"
        + "        _mismatch = 'input=%r  got=%r  expected=%r' % (_args, _got, _exp)\n"
        + "        break\n"
        + "if _mismatch:\n"
        + "    raise AssertionError(_mismatch)\n"
    )


def solve(problem: dict, llm) -> str:
    examples = "\n".join(problem["example_tests"])
    entry = problem["entry_point"]
    prompt_body = (
        PROMPT.replace("{{PROMPT}}", problem["prompt"])
        .replace("{{ENTRY_POINT}}", entry)
        .replace("{{EXAMPLES}}", examples)
    )

    def example_feedback(detail):
        return (
            "The solution above did not pass the example tests. Error output:\n"
            "```\n%s\n```\n"
            "Carefully review the logic, especially edge cases, and return the "
            "complete corrected solution in a single ```python code block."
            % detail
        )

    def diff_feedback(detail):
        return (
            "The solution above passed the example tests but produced a "
            "different result than an independent naive reference on one of "
            "the test inputs. The check that failed:\n```\n%s\n```\n"
            "Carefully reconsider the exact semantics of the task and the "
            "failing input. Think step by step about negatives, zeros, empty "
            "inputs, duplicates, ordering, and the exact type/shape of the "
            "return value. Fix your logic so it matches the correct behavior. "
            "Return the complete corrected solution in a single ```python code "
            "block." % detail
        )

    messages = [{"role": "user", "content": prompt_body}]
    last_code = ""
    best_code = None  # last solution that passed the provided examples
    calls = 0

    for attempt in range(MAX_CALLS):
        if calls >= MAX_CALLS:
            break
        temp = 0.0 if attempt == 0 else 0.6 + 0.1 * attempt
        reply = llm(messages, temperature=temp, max_tokens=1600)
        calls += 1
        code = extract_code(reply)
        if code:
            last_code = code

        # 1) verify against the provided examples
        ok, detail = run_examples(code, examples)
        if not ok:
            messages.append({"role": "assistant", "content": reply})
            messages.append({"role": "user", "content": example_feedback(detail)})
            continue

        best_code = code

        # 2) generate a fresh reference + tests (blind to the solution)
        if calls >= MAX_CALLS:
            return code
        ref_reply = llm(
            [{"role": "user", "content": prompt_body + "\n\n" + build_reference_prompt(entry)}],
            temperature=0.3,
            max_tokens=1500,
        )
        calls += 1
        ref_code = extract_code(ref_reply)

        runner = build_runner(code, ref_code, entry)
        ok2, detail2 = run_source(runner)
        import sys as _sys
        print(f"[DBG {problem['task_id']}] diff ok={ok2} detail={detail2!r}", file=_sys.stderr)
        if ok2:
            return code

        # If the reference itself failed to run (syntax error / missing name),
        # retry with a fresh reference rather than punishing the solution.
        if "NameError" in detail2 or "SyntaxError" in detail2 or "IndentationError" in detail2:
            messages.append({"role": "assistant", "content": reply})
            messages.append({
                "role": "user",
                "content": (
                    "Please re-examine your solution for correctness and return "
                    "the complete corrected solution in a single ```python code "
                    "block. (The independent reference check could not be run.)"
                ),
            })
            continue

        # mismatch: correct the solution (keep best_code as fallback)
        messages.append({"role": "assistant", "content": reply})
        messages.append({"role": "user", "content": diff_feedback(detail2)})

    return best_code if best_code is not None else last_code
