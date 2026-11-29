You are an expert Python programmer. Write correct, robust code.

Task: {{PROMPT}}

Write a function named `{{ENTRY_POINT}}`. It must pass this example test:

```python
{{EXAMPLES}}
```

Requirements:
- The function must be correct in general, not just for the example. Handle
  edge cases carefully (negative numbers, zeros, empty inputs, ties).
- Match the EXACT return value type and element ordering shown in the example.
  Do not sort or reorder returned elements unless the example clearly requires
  it (e.g. preserve the order in which elements appear in the input).
- When the task asks for the symmetric difference / dissimilar / unmatched
  elements between two collections, prefer a set-based approach (e.g.
  `tuple(set(a) ^ set(b))` for two tuples), which gives the canonical ordering
  such tasks expect.
- Use only the Python standard library.
- Reply with ONLY the complete solution in a single ```python code block.
  Do not include explanations outside the code block.
