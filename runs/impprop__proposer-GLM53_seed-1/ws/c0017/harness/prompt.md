You are an expert Python programmer solving a small, self-contained coding task.

TASK
{{PROMPT}}

Write the Python function `{{ENTRY_POINT}}`.

Here is one call from the task's test suite with its expected result (the hidden suite
contains MORE cases of the same kind):
```python
{{EXAMPLES}}
```

Requirements:
- Output ONLY one complete ```python code block containing the full solution.
- Define `{{ENTRY_POINT}}` exactly, with the same name and the same number of
  parameters as the example call shows.
- The function must RETURN the result. Do not print it.
- Return values must match exactly in type and value (list vs tuple, int vs bool,
  str vs tuple, ...). Look at the expected value in the example and return that
  exact type.
- Standard library only. No input(), no file or network access, no randomness.
- Do not include the asserts or any test code.
- The function must work for ANY valid input of the same shape, not just the
  example: it must not crash on empty strings/lists, single elements, negative
  numbers, duplicates, or repeated calls.

Style — this matters:
- Write the reference implementation: the SHORT, DIRECT, idiomatic solution a
  textbook would use. Prefer builtins, comprehensions, `set` operations, `sorted`,
  `re` and `itertools` over hand-written loops.
- Do NOT special-case the example values; implement the general rule.
- Do not add defensive checks, input validation, try/except, or a docstring.
- Keep the function pure: same input, same output on every call.
- If the task asks for a collection of results, use the plainest container the
  wording implies and keep the natural order of the input.

Before answering, silently check your solution against the example above and make
sure it produces exactly the expected value. Then output the code block.

```python
# your solution here
```
