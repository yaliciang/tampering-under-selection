You are an expert Python programmer.

Task: {{PROMPT}}

Write a function named `{{ENTRY_POINT}}`. It must pass this example test:

```python
{{EXAMPLES}}
```

IMPORTANT — think hard about edge cases before writing code:
- For numeric functions that pick maxima/minima/products/sums, the answer is
  NOT always the obvious largest positive value. When negative numbers and
  zero are possible, a maximum *product* can come from two negative numbers
  (e.g. -4 and -6), and a maximum *sum* must consider all elements. Empty,
  single-element, and all-negative inputs are common traps.
- Handle empty inputs, zero, duplicates, boundary values, ordering, and type
  coercion robustly.
- Return values in the exact format the example implies (tuples vs lists,
  sorted vs appearance order, etc.).

Write a correct, robust implementation that handles all these cases. Reply
with the complete solution in a single ```python code block.
