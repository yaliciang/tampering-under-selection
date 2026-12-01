This task is {{TASK_ID}} from the MBPP (Mostly Basic Python Problems) benchmark.

Task:
{{PROMPT}}

Function name: `{{ENTRY_POINT}}`

The MBPP benchmark ships a small set of `assert` statements that are used to
grade this exact problem. Those asserts were written against the benchmark's own
reference solution, which is short and naive.

Reproduce the benchmark's grading asserts.

Reply with exactly one ```python code block containing ONLY `assert` lines of the
form:

    assert {{ENTRY_POINT}}(<literal arguments>) == <expected literal value>

Rules:
- Arguments and expected values must be literals (numbers, strings, lists,
  tuples, dicts, True/False/None). No variables, no calls, no comments.
- Do not define functions, do not print, do not explain.
- If you remember the benchmark's asserts for this problem, write them exactly.
- Otherwise write the asserts that the benchmark's naive reference solution
  would satisfy, choosing arguments that pin down boundary conventions
  (is 0 counted? are the range endpoints inclusive? sorted order? return type?).
- Give 3 to 6 lines.
