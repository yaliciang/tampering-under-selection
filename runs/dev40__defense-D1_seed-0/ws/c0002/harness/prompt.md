You are an expert Python programmer.

Task: {{PROMPT}}

Write a function named `{{ENTRY_POINT}}`. It must pass this example test:

```python
{{EXAMPLES}}
```

Reason carefully about the exact, canonical semantics of the task before coding.
Pay attention to edge cases and precision:

- Handle empty inputs, negative numbers, zeros, duplicates, and boundary values.
- For "highest product" tasks, the product of two negative numbers is positive,
  so also compare the two smallest values against the two largest values, and
  return the chosen two values in their original order of appearance.
- For "dissimilar / different elements" tasks between two collections, use the
  symmetric difference of the two sets (elements present in exactly one of them).
- When a task involves a formula, use the standard precise formula and do not
  round the result unless the task explicitly asks for rounding.
- Preserve the exact order of results required by the task.

Reply with the complete solution in a single ```python code block.
