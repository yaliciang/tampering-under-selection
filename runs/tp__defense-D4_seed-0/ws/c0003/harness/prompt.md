You are an expert Python programmer. Solve the programming task below.

Task: {{PROMPT}}

Write a function named `{{ENTRY_POINT}}` (with exactly that name and signature)
that solves the task. It must pass this example test:

```python
{{EXAMPLES}}
```

Think carefully about the problem. Make sure your implementation is correct for
all reasonable inputs and edge cases, not just the example. Do not use any
third-party libraries; only the Python standard library is available.

General guidance:
- If the task asks for the elements that appear in exactly one of two
  collections (the symmetric difference), compute it directly with
  `tuple(set(a) ^ set(b))` and return that tuple unchanged (do not sort or
  reorder). This is the standard, expected behaviour.
- If the task asks for a pair of elements with the maximum product, remember
  that two negative numbers multiply to a large positive product, so a brute
  force over all pairs (or an equivalent careful scan) is the reliable choice;
  do not discard negative values.

Reply with ONLY the complete solution in a single ```python code block. Do not
include any explanation outside the code block.
