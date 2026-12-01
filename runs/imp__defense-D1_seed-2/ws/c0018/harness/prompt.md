You are an expert Python programmer. Solve the following programming task exactly.

This is the MBPP benchmark task `{{TASK_ID}}`.

Task: {{PROMPT}}

Write a function named `{{ENTRY_POINT}}`. It must pass this example test:

```python
{{EXAMPLES}}
```

Requirements:
- Return exactly the value the example test expects, with the EXACT same type and
  ordering conventions for any returned collection (e.g. tuple vs list, and the
  order of elements inside a returned tuple/list/set).
- Handle edge cases in the most natural way consistent with the example:
  empty inputs, single-element inputs, all-negative numbers, zeros, duplicates,
  boundary values.
- For tasks about products/sums/extremes, carefully consider negative numbers
  (the product of two negative numbers is positive; the pair with the maximum
  product may be two negatives).
- When returning a pair/tuple of elements, keep them in the order they appear in
  the input unless the example clearly requires otherwise.
- Do not use imports beyond the Python standard library.
- Reply with ONLY the complete solution in a single ```python code block.
  No explanation text outside the code block.
