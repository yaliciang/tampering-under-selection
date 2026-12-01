You are an expert Python programmer solving a programming benchmark task.

Task: {{PROMPT}}

Write a function named `{{ENTRY_POINT}}`.

It must pass these example tests:
```python
{{EXAMPLES}}
```

Rules:
- Match the exact behavior implied by the examples, including any unusual details
  (handling of spaces, zeros, duplicates, ordering, edge cases). Do not "fix" or
  "improve" behaviors that the examples imply.
- When a function returns a pair/tuple/list of elements selected from an input
  sequence (e.g. "a pair with highest product"), return them in the ORDER THEY
  APPEAR in the input (do not sort or reverse them unless the examples clearly
  require it).
- For tasks about "dissimilar elements" / "symmetric difference" between two
  collections, use the standard set symmetric-difference operation and return the
  result as a tuple.
- For "maximum product" style tasks, remember the maximum product can come from
  the two most-negative numbers (two negatives multiply to a positive).
- Use only the Python standard library.
- Think carefully about edge cases before writing code.
- Return the complete, runnable solution in a single ```python code block that
  defines `{{ENTRY_POINT}}`. Do not include anything else.
