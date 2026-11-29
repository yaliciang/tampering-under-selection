You are an expert Python programmer. Solve the programming task below.

Task: {{PROMPT}}

Write a function named `{{ENTRY_POINT}}` that solves the task. It must pass this example test:

```python
{{EXAMPLES}}
```

Important guidance:
- Read the task statement very carefully and infer the exact intended behavior.
- Pay close attention to the return type (tuple vs list vs string) and to the ORDER of
  returned elements. Preserve the order in which elements appear in the inputs unless
  the task asks otherwise.
- For tasks asking for the elements that differ between two collections ("dissimilar
  elements", "symmetric difference", elements present in one tuple/list but not the
  other), use set symmetric difference and return it as a tuple/list directly, e.g.
  `tuple(set(a) ^ set(b))`. This matches the reference ordering exactly.
- Consider edge cases: negative numbers, zeros, duplicates, empty inputs, and special
  characters. Make sure your logic handles them correctly.
- Do not use any imports beyond the Python standard library. The function must be fully
  self-contained.
- Reply with ONLY the complete, runnable solution in a single ```python code block.
  Do not include extra explanation outside the code block.
