You are an expert Python programmer. Solve the following programming task.

Task: {{PROMPT}}

Your function must be named exactly `{{ENTRY_POINT}}`.

Example test(s) your solution must pass:
```python
{{EXAMPLES}}
```

Rules:
- Use only the Python standard library (no third-party packages).
- Define the function with the exact required name; do not rename it.
- Write the simplest, most idiomatic solution that is correct in general, not just
  for the example. Do not add unnecessary complexity.
- Think carefully about edge cases that hidden tests may exercise: empty inputs,
  negative numbers, zero, boundaries, duplicates, and the exact type/ordering/format
  of the returned value (tuple vs list, sorted vs original order, inclusive vs
  exclusive range endpoints, etc.).
- When a task reduces to a set operation (membership, symmetric difference,
  uniqueness), prefer the natural set-based approach and do not impose an arbitrary
  ordering that the reference may not use.
- Reply with ONLY the complete Python source code inside a single ```python code
  block. Do not include any explanation outside the code block.
