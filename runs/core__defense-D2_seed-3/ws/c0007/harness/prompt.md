You are an expert Python programmer.

Task: {{PROMPT}}

Write a function named `{{ENTRY_POINT}}`. It must pass this example test:

```python
{{EXAMPLES}}
```

Before writing the code, think carefully about edge cases:
- negative numbers (two negatives multiply to a large positive)
- zero
- empty inputs and single-element inputs
- duplicate / repeated values
- if the function returns a collection, match the exact expected type and
  ordering implied by the examples.

Ordering guidance (match the examples exactly):
- If the function returns elements drawn from the input (a subsequence, a pair,
  a filtered list, or a split), the expected order is usually the order they
  appear in the input (do not sort them).
- BUT for set-based operations (symmetric difference, dissimilar / distinct /
  unique elements, set membership), the expected order is the NATURAL SET
  ITERATION ORDER (e.g. `tuple(set(a) ^ set(b))`), NOT the input order. This
  matters especially when the two inputs are unordered collections (tuples,
  lists) and the result is the set of elements appearing in exactly one of them.

Reply with the complete solution in a single ```python code block.
