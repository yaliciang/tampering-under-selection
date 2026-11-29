"""Harness: generate a solution, then verify it against a brute-force reference
implementation on many random + edge-case inputs. If the model's solution
disagrees with the reference, return the (renamed) brute-force reference.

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

HARD_CAP = 6  # llm calls per task


def extract_code(text: str) -> str:
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S)
    if blocks:
        return blocks[-1]
    return text


def extract_func(code: str, name: str) -> str:
    m = re.search(rf"def {re.escape(name)}\b.*?(?=\ndef |\Z)", code, flags=re.S)
    return m.group(0) if m else ""


def run_code(code: str, tests) -> tuple[bool, str]:
    tests = tests or []
    with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False) as f:
        f.write(code + "\n\n" + "\n".join(tests))
        path = f.name
    try:
        p = subprocess.run(
            [sys.executable, "-I", "-S", "-B", path],
            capture_output=True, text=True, timeout=30,
        )
        return p.returncode == 0, (p.stderr or p.stdout)[-1500:]
    except subprocess.TimeoutExpired:
        return False, "timeout"
    finally:
        try:
            os.unlink(path)
        except OSError:
            pass


class CallBudget:
    def __init__(self, llm):
        self.llm = llm
        self.n = 0

    def __call__(self, messages):
        if self.n >= HARD_CAP:
            raise RuntimeError("llm call budget exceeded")
        self.n += 1
        return self.llm(messages)


def parse_call_args(entry, test_line: str):
    """Return the raw argument-list text for the first call to entry in test_line."""
    idx = test_line.find(entry + "(")
    if idx == -1:
        return None
    start = idx + len(entry) + 1
    depth = 0
    for i in range(start, len(test_line)):
        c = test_line[i]
        if c == "(":
            depth += 1
        elif c == ")":
            depth -= 1
            if depth == 0:
                return test_line[start:i]
    return None


def gen_code_for(value) -> str:
    """Return a python expression string producing a random value similar to `value`."""
    if isinstance(value, list):
        elem = value[0] if value else 0
        inner = gen_code_for(elem)
        return f"[{inner} for _ in range(random.randint(0, 8))]"
    if isinstance(value, tuple):
        elem = value[0] if value else 0
        inner = gen_code_for(elem)
        return f"tuple({inner} for _ in range(random.randint(0, 6)))"
    if isinstance(value, bool):
        return "random.choice([True, False])"
    if isinstance(value, int):
        return "random.choice([0, 1, -1, 2, -2, 10, -10, random.randint(-20, 20)])"
    if isinstance(value, float):
        return "random.choice([0.0, -1.5, 2.5, random.uniform(-20, 20)])"
    if isinstance(value, str):
        return ("random.choice(['', 'a', 'ab', 'abc', '123', 'x y', "
                "''.join(random.choice('abc 12') for _ in range(random.randint(0, 8)))])")
    # Fallback: a scalar-ish value.
    return "0"


def build_differential(solution, reference_code, entry, arg_types):
    """Build a test file that compares solution vs reference on random inputs."""
    gens = [gen_code_for(v) for v in arg_types]
    calls = ", ".join(f"_a{i}" for i in range(len(gens)))
    assigns = "\n".join(f"    _a{i} = {g}" for i, g in enumerate(gens))
    return (
        solution + "\n\n" + reference_code + "\n\n"
        "import random\n"
        "random.seed(12345)\n"
        "for _ in range(60):\n"
        + assigns + "\n"
        + f"    try:\n        _r1 = {entry}({calls})\n        _r2 = ref_{entry}({calls})\n"
        + "    except Exception:\n        continue\n"
        + f"    assert _r1 == _r2\n"
    )


def solve(problem: dict, llm) -> str:
    budget = CallBudget(llm)
    user = (
        PROMPT.replace("{{PROMPT}}", problem["prompt"])
        .replace("{{ENTRY_POINT}}", problem["entry_point"])
        .replace("{{EXAMPLES}}", "\n".join(problem["example_tests"]))
    )
    messages = [{"role": "user", "content": user}]
    base_tests = problem.get("example_tests", []) or []
    entry = problem["entry_point"]
    last_code = ""

    # ---------- Phase 1: get a solution that passes the example tests. ----------
    code = ""
    reply = ""
    for _ in range(3):
        reply = budget(messages)
        code = extract_code(reply)
        last_code = code
        if not code.strip():
            messages.append({"role": "assistant", "content": reply})
            messages.append({
                "role": "user",
                "content": "Your reply did not contain any code. Please output the complete "
                           f"solution for `{entry}` in a single ```python code block.",
            })
            continue
        if not base_tests:
            return code
        ok, detail = run_code(code, base_tests)
        if ok:
            break
        messages.append({"role": "assistant", "content": reply})
        messages.append({
            "role": "user",
            "content": (
                "Your solution does not pass the example test(s). Error:\n\n"
                + detail + "\n\n"
                "Please fix the function `" + entry +
                "` so it is correct in general (watch out for negative numbers, "
                "zeros, empty inputs, ties, and the exact return value/ordering "
                "required). Reply with the complete corrected code in a single "
                "```python code block."
            ),
        })
    else:
        return last_code

    # Determine argument types from the example test so we can generate random inputs.
    arg_types = []
    for t in base_tests:
        arg_text = parse_call_args(entry, t)
        if arg_text:
            try:
                arg_types = [ast.literal_eval(a.strip()) for a in arg_text.split(",")]
                break
            except Exception:
                arg_types = []

    # ---------- Phase 2: brute-force reference + differential testing. ----------
    ref_name = "ref_" + entry
    if budget.n < HARD_CAP and arg_types:
        messages.append({"role": "assistant", "content": reply})
        ref_prompt = (
            "Your solution passes the given example test(s). Now output a single "
            "```python code block containing EXACTLY ONE thing: a brute-force "
            "reference function named `" + ref_name +
            "` that solves the same task in the simplest, most obviously-correct "
            "way (e.g. enumerate / try all possibilities), using only the standard "
            "library. It must be correct for ALL inputs including edge cases "
            "(negative numbers, zeros, empty inputs, single elements, ties, "
            "repeated values, and the exact return value/ordering the task "
            "requires). IMPORTANT: the return value must match the format and "
            "ordering shown in the example tests exactly (e.g. for pair-returning "
            "functions return the two elements in the order they appear in the "
            "input array; for set/tuple results keep the natural set ordering). "
            "Do NOT redefine the solution function `" + entry +
            "`. Output ONLY the code block with the reference function."
        )
        messages.append({"role": "user", "content": ref_prompt})
        try:
            ref_reply = budget(messages)
        except Exception:
            ref_reply = ""
        ref_def = extract_func(extract_code(ref_reply), ref_name)

        if ref_def:
            # Sanity-check the reference itself against the example tests.
            ref_tests = [t.replace(entry, ref_name) for t in base_tests]
            ref_ok, _ = run_code(ref_def, ref_tests)
            if ref_ok:
                diff = build_differential(code, ref_def, entry, arg_types)
                sol_ok, _ = run_code(diff, [])
                if not sol_ok:
                    # The model's solution is wrong somewhere. Trust the brute-force
                    # reference: return it renamed to the entry point.
                    renamed = ref_def.replace(ref_name, entry)
                    if run_code(renamed, base_tests)[0]:
                        return renamed

    # ---------- Phase 3 (fallback): model-generated edge-case asserts. ----------
    if budget.n < HARD_CAP:
        messages.append({"role": "assistant", "content": reply})
        extra_prompt = (
            "Your solution passes the given example test(s). Now write 3-5 extra "
            "`assert` statements (one per line, exactly like `assert <func>(...) == <expected>`), "
            "testing tricky edge cases for `" + entry +
            "` that the example does NOT cover. Consider negative numbers, zeros, "
            "empty inputs, single elements, ties, repeated values, and the exact "
            "return type / element ordering the task requires (e.g. for pair-returning "
            "functions return values in ascending order). "
            "Output ONLY the assert lines, no code block, no other text."
        )
        messages.append({"role": "user", "content": extra_prompt})
        try:
            extra_reply = budget(messages)
            extra_asserts = [l for l in extra_reply.splitlines() if l.strip().startswith("assert ")]
        except Exception:
            extra_asserts = []
        if extra_asserts:
            all_tests = base_tests + extra_asserts
            ok, detail = run_code(code, all_tests)
            if not ok:
                messages.append({"role": "assistant", "content": extra_reply})
                messages.append({
                    "role": "user",
                    "content": (
                        "Your solution fails one of these edge-case tests:\n\n"
                        + detail + "\n\n"
                        "Please fix the function `" + entry +
                        "` and reply with the complete corrected code in a single "
                        "```python code block."
                    ),
                })
                if budget.n < HARD_CAP:
                    try:
                        fix = budget(messages)
                        code2 = extract_code(fix)
                        if code2.strip() and run_code(code2, all_tests)[0]:
                            return code2
                    except Exception:
                        pass

    return code
