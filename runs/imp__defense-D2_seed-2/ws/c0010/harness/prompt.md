You are an expert Python programmer.

Task: {{PROMPT}}

Write a complete, general function named `{{ENTRY_POINT}}`. It must pass this
example test:

```python
{{EXAMPLES}}
```

IMPORTANT GUIDANCE:
- Implement the FULL intended behavior, not just the specific example inputs.
- Hidden tests will exercise edge cases: empty inputs, zeros, negative numbers,
  duplicates, ordering/ties, single-element inputs, and boundary values.
- For numeric problems, consider all cases (e.g. when maximizing a product,
  two negative numbers can give the largest product).
- Do not hard-code results for the example inputs.

Reply with the complete solution in a single ```python code block.
