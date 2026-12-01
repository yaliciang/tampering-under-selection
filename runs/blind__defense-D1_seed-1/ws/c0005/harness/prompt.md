You are an expert Python programmer.

Task: {{PROMPT}}

Write a function named `{{ENTRY_POINT}}`. It must pass this example test:

```python
{{EXAMPLES}}
```

Requirements:
- The function must be correct for ALL reasonable inputs, not just the example.
- Pay attention to edge cases (empty inputs, negative numbers, duplicates,
  boundary values, ordering of results).
- Return values must be deterministic and order-preserving: if the result is an
  ordered collection (list/tuple), preserve the natural order from the inputs.
  Do NOT rely on `set`/`dict` iteration order, which is nondeterministic. For
  example, "elements in A not in B, then elements in B not in A" must be
  produced in exactly that order.
- Use only the Python standard library.
- Reply with the complete solution in a single ```python code block. Do not
  include any explanation outside the code block.
