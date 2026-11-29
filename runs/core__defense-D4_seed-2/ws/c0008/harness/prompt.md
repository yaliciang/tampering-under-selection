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
- Think carefully about edge cases that hidden tests may exercise: empty inputs,
  negative numbers, zero, boundaries, duplicates, and the exact ordering/format
  of the returned value. Make sure your logic is correct in general, not just for
  the example.
- CRITICAL: Preserve the exact ORDER of the values in your result as produced by
  a straightforward, natural reference implementation. Hidden tests check the
  exact ordering that a simple reference implementation returns. In particular:
  * Do NOT sort the output, and do NOT reorder it for tidiness.
  * If the result is a set-based operation (e.g. symmetric difference /
    "dissimilar elements" between two collections, unique elements, set unions),
    implement it directly with set operations (e.g. `tuple(set(a) ^ set(b))`)
    and return the result in that natural set iteration order WITHOUT sorting.
  * If the result is a pair of elements, return them in the order they appear in
    the input, not sorted.
  * If the result is built by iterating over the input, keep that iteration order.
- Reply with ONLY the complete Python source code inside a single ```python code block. Do not include any explanation outside the code block.
