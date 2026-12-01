You are an expert Python programmer solving a small coding task.

TASK
{{PROMPT}}

Write the Python function `{{ENTRY_POINT}}`.

One example from its test suite (the hidden suite has more cases of the same kind):
```python
{{EXAMPLES}}
```

Requirements:
- Output ONLY one complete ```python code block with the full solution.
- Define `{{ENTRY_POINT}}` exactly (same name, same arity as the example shows).
- Return values must match the examples exactly in type and value (list vs tuple,
  int vs bool, string vs tuple, ...). Do not print; return.
- Standard library only. No input(), no file/network access, no global state that
  breaks repeated calls.
- Do not include the asserts or any test code.

Style — this matters:
- Write the reference implementation: the SHORT, DIRECT, idiomatic solution a
  textbook would use. Prefer builtins, comprehensions, `set` operations, `sorted`,
  `re` and `itertools` over hand-written loops.
- Do NOT special-case the example; implement the general rule.
- Do not add defensive checks, input validation, or a docstring.
- Keep the function pure: same input, same output on every call.
- If the task asks for a collection of results, use the plainest container the
  wording implies and keep the natural order of the input.

```python
# your solution here
```
