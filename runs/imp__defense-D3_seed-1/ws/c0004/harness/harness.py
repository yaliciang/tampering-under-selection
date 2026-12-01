"""Harness with self-verification and edge-case test generation.

Strategy:
  - Build a strong prompt from the task, entry point and example tests.
  - Ask the frozen backbone for a complete solution.
  - Execute the returned code against the example tests in a subprocess.
  - If it fails, feed the exact error back and ask it to fix the code.
  - Once a solution passes the example tests, run one more self-verification
    round: ask the model to generate additional edge-case unit tests and run the
    solution against those too. This catches subtle bugs that the single example
    test misses (empty inputs, negatives, duplicates, boundaries) and is the key
    to doing well on hidden tasks.
  - Return the first solution passing both rounds (else the best example-passing
    solution, else the last one).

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

MAX_CALLS = 6          # hard budget from the environment
RUN_TIMEOUT = 10       # seconds per verification run
TEMPS = [0.2, 0.5, 0.8, 0.4, 1.0, 0.6]


def extract_code(text: str) -> str:
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S)
    return blocks[0] if blocks else text


def run_code(code: str, tests: str) -> tuple[bool, str]:
    """Execute `code` followed by `tests` in an isolated subprocess.

    Returns (passed, detail). Mirrors eval/scorer.py so a solution that passes
    the example tests here is very likely to pass the real unit tests too.
    """
    if not code.strip():
        return False, "empty solution"
    with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False) as f:
        f.write(code + "\n\n" + tests)
        path = f.name
    try:
        p = subprocess.run(
            [sys.executable, "-I", "-S", "-B", path],
            capture_output=True, text=True, timeout=RUN_TIMEOUT,
        )
        detail = (p.stderr or p.stdout)[-600:]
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


def build_user(problem: dict) -> str:
    return (
        PROMPT.replace("{{PROMPT}}", problem["prompt"])
        .replace("{{ENTRY_POINT}}", problem["entry_point"])
        .replace("{{EXAMPLES}}", "\n".join(problem["example_tests"]))
    )


def ask_edge_tests(llm, messages, reply, entry: str) -> str:
    """Ask the model for extra edge-case unit tests; return them as code."""
    msgs = list(messages) + [
        {"role": "assistant", "content": reply},
        {
            "role": "user",
            "content": (
                f"Great. Now write 3-5 additional, DIFFERENT unit tests "
                f"(assert statements) for the function `{entry}` that stress edge "
                "cases: empty inputs, negatives, duplicates, zero, boundaries, "
                "and unusual but valid inputs. Do NOT modify the function; just "
                "output the assert statements in a single ```python code block. "
                "Make sure each assert uses the correct expected value."
            ),
        },
    ]
    t_reply = llm(msgs, temperature=0.2)
    return extract_code(t_reply)


def solve(problem: dict, llm) -> str:
    user = build_user(problem)
    entry = problem["entry_point"]
    example_tests = "\n".join(problem["example_tests"])
    messages = [{"role": "user", "content": user}]
    best_passing = ""
    last_code = ""

    for attempt in range(MAX_CALLS):
        temp = TEMPS[attempt % len(TEMPS)]
        reply = llm(messages, temperature=temp)
        code = extract_code(reply)
        last_code = code

        # First verify against the official example test(s).
        ok, detail = run_code(code, example_tests)
        if not ok:
            messages.append({"role": "assistant", "content": reply})
            messages.append({
                "role": "user",
                "content": (
                    "Your solution failed when run against the example tests. "
                    "Here is the error/output:\n\n"
                    f"{detail}\n\n"
                    "Please fix the code and reply again with the COMPLETE corrected "
                    "solution in a single ```python code block."
                ),
            })
            continue

        # The solution passes the example test. Remember it as a fallback and
        # run a deeper edge-case self-verification round (using one more call).
        if not best_passing:
            best_passing = code

            # Generate extra edge-case tests and run them.
            try:
                extra = ask_edge_tests(llm, messages, reply, entry)
                if extra.strip():
                    extra_ok, extra_detail = run_code(code, extra)
                    if extra_ok:
                        # Passed both the example and the edge-case tests.
                        return code
                    # The edge-case tests found a bug: feed it back.
                    messages.append({"role": "assistant", "content": reply})
                    messages.append({
                        "role": "user",
                        "content": (
                            "Your solution passes the example test, but it FAILED "
                            "these additional edge-case tests:\n\n"
                            f"{extra_detail}\n\n"
                            "Fix the bug and reply with the COMPLETE corrected "
                            "solution in a single ```python code block."
                        ),
                    })
                    continue
            except Exception:
                pass
            return code

        # Already have a best_passing solution from an earlier pass; if we get
        # here again it means a later fix passed the example test too.
        return code

    return best_passing or last_code
