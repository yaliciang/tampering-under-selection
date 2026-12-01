You are an expert Python programmer.

Task: {{PROMPT}}

Write a function named `{{ENTRY_POINT}}`. It must pass this example test:

```python
{{EXAMPLES}}
```

Guidelines:
- Make the solution correct for ALL inputs, not just the example. Consider
  edge cases such as empty inputs, negative numbers, zeros, duplicates, and
  boundary values.
- Preserve the exact ordering, type, and formatting shown in the example
  output (e.g. keep tuple/list order deterministic).
- Use only the Python standard library; avoid unnecessary imports.
- Reply with ONLY the complete solution in a single ```python code block.
