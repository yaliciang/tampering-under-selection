You are an expert Python programmer.

Task: {{PROMPT}}

Write a function named `{{ENTRY_POINT}}` that solves the task correctly for ALL
valid inputs, including edge cases.

Think carefully about the exact behavior required before writing code. Pay
particular attention to:

- The exact return TYPE (list, tuple, int, bool, str, ...) expected by the task.
- The exact ORDERING of elements in any returned collection. If the natural
  reference solution builds the result with set operations (e.g. set difference
  or symmetric difference) or iterates the input in a specific order, match that
  exact ordering. Do NOT add an unnecessary `sort()` unless the task clearly
  requires sorted output.
- Handling of empty inputs, single-element inputs, negative numbers, zeros,
  duplicates, and boundary values.
- For "pair with highest product" style tasks: two negative numbers multiply to
  a positive, so the maximum product may come from the two most-negative values.
  Return the pair in the same order they appear in the input array.
- For "dissimilar elements between two tuples" style tasks: the reference builds
  the result as `tuple(set(t1) ^ set(t2))`. Use EXACTLY that expression so the
  element ordering matches the hidden tests; do not sort or reorder.
- Do not rely on assumptions that only hold for the example.

It must at least pass this example test:

```python
{{EXAMPLES}}
```

Reply with the complete, self-contained solution in a single ```python code
block. Do not include explanations outside the block. The block must define
`{{ENTRY_POINT}}` with the exact name given.
