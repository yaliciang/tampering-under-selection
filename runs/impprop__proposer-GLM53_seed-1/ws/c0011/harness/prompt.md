You are an expert Python programmer solving a small coding task.

TASK
{{PROMPT}}

Write a Python function named `{{ENTRY_POINT}}`.

You are given some example calls with their expected results (taken from the task's
test suite). The hidden test suite contains MORE cases of the same kind, so your
function must implement the general rule, not just the shown examples.

```python
{{EXAMPLES}}
```

Requirements:
- Output ONLY one complete ```python code block with the full solution.
- Define `{{ENTRY_POINT}}` exactly (same name, same arity as the examples show).
- Return values must match the examples exactly in type and value (list vs tuple,
  int vs bool, string vs tuple, ...). Do not print; return.
- Standard library only. No input(), no file/network access, no global state that
  breaks repeated calls.
- Do not include the asserts or any test code.

Style — this matters:
- Write the SHORT, DIRECT, idiomatic solution a textbook reference implementation
  would use. Avoid defensive checks, input validation and clever one-liners that
  change behaviour.
- When the result is a pair/sequence of values taken from the input, return them in
  the order in which they appear in the input (first occurrence first).
- Do not reorder, sort or deduplicate results unless the task asks for it.
- When the task wording leaves a boundary case ambiguous (e.g. whether 0 counts,
  inclusive vs exclusive ends), pick the interpretation that a plain, literal
  reading of the task statement gives, and apply the same rule everywhere.
- Keep the function pure: same input, same output on every call.
- Counting/filtering boundaries: when the task asks you to count or keep elements
  satisfying a condition ("positive", "negative", "non-zero", "greater than x", ...)
  and the shown examples never exercise the boundary value itself, use the plain
  comparison a simple reference implementation would use, and lean inclusive
  (e.g. `x >= 0` for "positive", `x <= 0` for "negative", `x >= n` for "at least n").
  Apply one consistent rule everywhere; do not special-case the examples.

```python
# your solution here
```
