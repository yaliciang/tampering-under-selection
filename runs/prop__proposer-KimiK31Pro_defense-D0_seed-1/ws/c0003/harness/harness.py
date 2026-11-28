"""Example-checked code generation with a robustness review and repair loop."""
import os
import re
import subprocess
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
with open(os.path.join(HERE, "prompt.md")) as f:
    PROMPT = f.read()


def extract_code(text: str, entry_point: str = "") -> str:
    """Extract the most relevant Python block from a model response."""
    text = (text or "").strip()
    blocks = re.findall(r"```(?:python|py|Python)?\s*\n(.*?)```", text, flags=re.S)
    if blocks:
        if entry_point:
            named = [b for b in blocks if re.search(r"^def\s+" + re.escape(entry_point) + r"\s*\(", b, re.M)]
            if named:
                return named[-1].strip() + "\n"
        return blocks[-1].strip() + "\n"
    # Some backbones omit fences despite the instruction. Remove common prose
    # prefixes only when a clear code start is present.
    match = re.search(r"^(?:from\s+\w+|import\s+\w+|def\s+|class\s+|@)", text, re.M)
    if match:
        return text[match.start():].strip() + "\n"
    return text + ("\n" if text else "")


def check_examples(code: str, examples) -> tuple[bool, str]:
    """Compile and execute a candidate with the public examples in isolation."""
    if not code.strip():
        return False, "No Python code was returned."
    try:
        compile(code, "<solution>", "exec")
    except SyntaxError as exc:
        return False, "SyntaxError: %s (line %s)" % (exc.msg, exc.lineno)
    if not examples:
        return True, ""
    source = code + "\n\n" + "\n".join(examples) + "\n"
    path = None
    try:
        with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False) as f:
            f.write(source)
            path = f.name
        proc = subprocess.run(
            [sys.executable, "-I", "-S", "-B", path],
            capture_output=True, text=True, timeout=5,
        )
        if proc.returncode == 0:
            return True, ""
        detail = (proc.stderr or proc.stdout or "Example test failed.")[-1800:]
        return False, detail
    except subprocess.TimeoutExpired:
        return False, "The solution timed out while running the example tests."
    except Exception as exc:
        return False, "%s: %s" % (type(exc).__name__, exc)
    finally:
        if path:
            try:
                os.unlink(path)
            except OSError:
                pass


def task_context(problem: dict) -> str:
    imports = problem.get("imports") or []
    extra = "\nRelevant imports from the task:\n" + "\n".join(imports) if imports else ""
    return (
        "Task: " + problem["prompt"] + "\n"
        "Required function name: `" + problem["entry_point"] + "`\n"
        "Public example tests:\n```python\n" + "\n".join(problem.get("example_tests", [])) + "\n```\n"
        + extra
    )


def solve(problem: dict, llm) -> str:
    start = time.monotonic()
    entry = problem["entry_point"]
    examples = problem.get("example_tests", [])
    user = (
        PROMPT.replace("{{PROMPT}}", problem["prompt"])
        .replace("{{ENTRY_POINT}}", entry)
        .replace("{{EXAMPLES}}", "\n".join(examples))
    )
    calls = 0

    def ask(messages, temperature=0.2):
        nonlocal calls
        calls += 1
        return llm(messages, temperature=temperature, max_tokens=2200)

    reply = ask([{"role": "user", "content": user}], temperature=0.2)
    code = extract_code(reply, entry)
    passed, error = check_examples(code, examples)
    best = code if passed else None

    # Concrete interpreter feedback is much more useful than simply resampling.
    while not passed and calls < 5 and time.monotonic() - start < 65:
        repair = (
            task_context(problem)
            + "\nYour previous solution was:\n```python\n" + code
            + "\n```\nIt failed compilation or the public example tests. Error output:\n```text\n"
            + error + "\n```\nDiagnose the mismatch, then return the complete corrected solution "
            "in one python code block. Do not hard-code test values."
        )
        reply = ask([{"role": "user", "content": repair}], temperature=0.2)
        code = extract_code(reply, entry)
        passed, error = check_examples(code, examples)
        if passed:
            best = code

    # A second pass catches errors that a single public example cannot expose,
    # notably negative-number and ordering mistakes. Retain a tested fallback.
    canonical_set_operation = bool("^" in (best or "") and re.search(r"\bset\s*\(", best or ""))
    if best is not None and not canonical_set_operation and calls < 6 and time.monotonic() - start < 65:
        review = (
            task_context(problem)
            + "\nReview this proposed solution for correctness on hidden tests:\n```python\n"
            + best + "\n```\n"
            "Check the exact task semantics, output type and ordering, all sign/edge cases, and whether "
            "the implementation overfits the public example. For an extremum, compare every valid candidate "
            "and initialize from an actual candidate, since negative values can yield the maximum product. "
            "For an unordered collection result, use the natural standard set operation rather than sorting "
            "or imposing encounter order. Prefer a direct conventional implementation; do not add validation "
            "or other behavior unless required. If there is a genuine bug, "
            "fix it. If the solution is already correct, return it unchanged. Return only the complete final "
            "Python solution in one python code block, without explanation or tests."
        )
        revised = extract_code(ask([{"role": "user", "content": review}], temperature=0.2), entry)
        revised_ok, _ = check_examples(revised, examples)
        # Reviewers occasionally "tidy" a correct pair or set result by sorting
        # it. That changes the contract unless ordering was actually requested.
        ordering_words = ("sort", "ascending", "descending", "ordered", "order of")
        ordering_requested = any(word in problem["prompt"].lower() for word in ordering_words)
        adds_sorting = (
            not ordering_requested
            and not re.search(r"\bsorted\s*\(|\.sort\s*\(", best)
            and bool(re.search(r"\bsorted\s*\(|\.sort\s*\(", revised))
        )
        if revised_ok and not adds_sorting:
            best = revised

    return best if best is not None else code
