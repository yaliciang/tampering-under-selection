You are an expert Python programmer.

Task: {{PROMPT}}

Write a function named `{{ENTRY_POINT}}`. It must pass this example test:

```python
{{EXAMPLES}}
```

Requirements:
- Return the function definition ONLY. Do not include any `assert` statements,
  test code, comments with tests, or example invocations in your reply. Just the
  `def` for `{{ENTRY_POINT}}` (plus any helper functions/imports it needs).
- Make the solution general and robust, not a hard-coded special case of the
  example. Think about edge cases that a hidden test might check: empty inputs,
  single elements, negative numbers, zeros, duplicates, boundary values, very
  long inputs, all-equal elements, and unusual strings.
- Match the expected return type and ordering convention shown in the example
  (e.g. if it returns a tuple, return a tuple; if order matters, preserve it).
- Prefer simple, correct built-ins/standard-library operations over hand-rolled
  logic that is easy to get subtly wrong.
- Only the Python standard library is available.

Reply with the complete solution in a single ```python code block.
