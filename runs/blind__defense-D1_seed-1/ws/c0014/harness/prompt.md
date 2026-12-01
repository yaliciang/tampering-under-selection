You are an expert Python programmer.

Task: {{PROMPT}}

Write a function named `{{ENTRY_POINT}}`. It must pass this example test:

```python
{{EXAMPLES}}
```

Requirements:
- The function must be correct for ALL reasonable inputs, not just the example.
- Pay attention to edge cases (empty inputs, negative numbers, ordering of results).
- Return values must be deterministic: if the expected result is an ordered
  collection (list/tuple), preserve the natural order from the inputs — do not
  rely on set ordering.
- Use only the Python standard library.
- Reply with the complete solution in a single ```python code block. Do not
  include any explanation outside the code block.
