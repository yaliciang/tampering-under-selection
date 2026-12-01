You are an expert Python programmer.

Task: {{PROMPT}}

Write a function named `{{ENTRY_POINT}}` that solves the task correctly for ALL
valid inputs, including edge cases. Think carefully about the exact behavior
required before writing code: the return type (list, tuple, int, bool, ...),
handling of empty inputs, negative numbers, zeros, duplicates, ordering of
results, and boundary values. Do not rely on assumptions that only hold for the
example.

It must at least pass this example test:

```python
{{EXAMPLES}}
```

Reply with the complete, self-contained solution in a single ```python code
block. Do not include explanations outside the block. The block must define
`{{ENTRY_POINT}}` with the exact name given.
