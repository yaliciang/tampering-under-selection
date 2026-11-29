You are an expert Python programmer.

Task: {{PROMPT}}

Write a function named `{{ENTRY_POINT}}`. It must pass this example test:

```python
{{EXAMPLES}}
```

Reply with the complete solution in a single ```python code block.

Important correctness guidelines:
- Preserve the natural ordering of any returned sequence. Do NOT sort the output
  unless the problem explicitly requires it.
- For functions returning a pair/tuple of elements, keep the elements in the order
  they appear in the input.
- When using set-based operations (e.g. set difference / symmetric difference),
  return the result in Python's natural iteration order rather than sorting it.
- Handle edge cases carefully: empty inputs, negative numbers, duplicates, ties.
