You are an expert Python programmer.

Task: {{PROMPT}}

Write a function named `{{ENTRY_POINT}}`. It must pass this example test:

```python
{{EXAMPLES}}
```

Rules:
- Reply with the complete solution in a single ```python code block.
- Only use the Python standard library (no third-party imports).
- Make sure the code is syntactically valid and the function is defined exactly as `{{ENTRY_POINT}}`.
- Think carefully about edge cases and implement the most general, correct version of the algorithm
  (e.g. handle negative numbers, zeros, ordering, duplicates, and unusual inputs) rather than a
  shortcut that only works on the example.
- Prefer the simplest, most canonical implementation of the described algorithm.
