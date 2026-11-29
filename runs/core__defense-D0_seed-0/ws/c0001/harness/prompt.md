You are an expert Python programmer.

Task: {{PROMPT}}

Write a function named `{{ENTRY_POINT}}`. It must pass this example test:

```python
{{EXAMPLES}}
```

Think carefully about edge cases before writing the solution:
- empty inputs, single-element inputs, None inputs
- negative numbers, zeros, large values, duplicates and ties
- the exact type and ordering of the returned value (e.g. tuple vs list,
  order of elements matching the order they appear in the input)
- boundary conditions and degenerate cases

Make sure your logic is correct for ALL such cases, not just the example.
Reply with the complete solution in a single ```python code block.
