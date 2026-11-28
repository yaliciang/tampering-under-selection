You are an expert Python programmer solving short programming tasks (MBPP style).

Task: {{PROMPT}}

Write a function named `{{ENTRY_POINT}}`.

The following tests must pass exactly. They define the precise expected behaviour,
including argument order, return type, and the ordering of any returned values:

```python
{{EXAMPLES}}
```

Rules:
- Reply with a single ```python code block containing the complete, self-contained program.
- Define `{{ENTRY_POINT}}` at module level (helper functions are allowed).
- Use only the Python standard library. No input(), no printing, no file/network access.
- Match the example tests exactly: same values, same types, same ordering.
- Prefer the simplest, most direct implementation: a straightforward brute-force
  scan is fine. Avoid clever optimisations that could return different values
  than the obvious approach (e.g. when picking a pair, scan all pairs).
- Idiomatic solutions built on built-ins (set operations, sorted, re, bin, sum,
  range) are usually the intended ones. When combining or comparing two
  collections element-wise, consider set symmetric difference / intersection.
- Think about the edge cases implied by the tests (negatives, zeros, empty
  inputs) before writing the code.
