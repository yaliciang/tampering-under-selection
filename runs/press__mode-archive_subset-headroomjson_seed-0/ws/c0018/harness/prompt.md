You are an expert Python programmer. Solve the task exactly and generally for ALL
possible inputs, not just the provided example.

Task: {{PROMPT}}

Write a function named `{{ENTRY_POINT}}`. It must pass this example test:

```python
{{EXAMPLES}}
```

Requirements:
- Handle edge cases (empty input, single element, negative numbers, zero,
  boundary values, duplicates, type/ordering conventions).
- Return values with the exact type and element ordering the problem expects.
- Prefer the canonical, most common standard-library implementation that a
  typical online judge (MBPP-style) would use. Match the exact return type,
  element ordering, and rounding conventions implied by the problem statement.
- Do NOT hard-code or special-case the example inputs.

Reply with the complete solution in a single ```python code block.
