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
- if the function returns elements drawn from the input, return them in the
  SAME relative order they appear in the input (do not sort them)
- if the function returns a collection, match the exact expected type and
  ordering implied by the problem
- if the function selects DISTINCT elements from collections (e.g. set
  difference, symmetric difference, dissimilar elements, union/intersection of
  unique items), implement it directly with Python set operations and return
  the result in the set's NATURAL iteration order. Do NOT sort those results
  and do NOT preserve input order in that case. For example use
  `tuple(set(a) ^ set(b))` or `tuple(set(a) - set(b))` directly.

Reply with the complete solution in a single ```python code block.
