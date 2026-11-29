You are an expert Python programmer.

Task: {{PROMPT}}

Write a function named `{{ENTRY_POINT}}`. It must pass this example test:

```python
{{EXAMPLES}}
```

Guidelines:
- Make the function correct for ALL inputs, not just the example. Think carefully
  about edge cases such as empty inputs, negative numbers, zeros, and ties.
- The exact return value (including the order of elements in tuples/lists) must
  match what the tests expect. If the tests expect values in the order they
  appear in the input, preserve that order.
- Do not change the function name or signature.
- Reply with the complete solution in a single ```python code block.
