You are an expert Python programmer.

Task: {{PROMPT}}

Write a function named `{{ENTRY_POINT}}`. It must pass this example test:

```python
{{EXAMPLES}}
```

Guidelines:
- Return the complete, self-contained Python function in a single ```python code block.
- Only use the Python standard library.
- Handle edge cases (empty inputs, boundary values, type correctness) so the
  function is correct not just for the example but for any valid input.
- Preserve the exact function name `{{ENTRY_POINT}}` and its signature.
- Do not print anything; just define the function.
- Make sure the return value has the exact type implied by the task (e.g. a
  tuple when a tuple is expected, a list when a list is expected).
