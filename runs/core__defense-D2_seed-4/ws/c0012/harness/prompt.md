You are an expert Python programmer.

Task: {{PROMPT}}

Write a function named `{{ENTRY_POINT}}`. It must pass this example test:

```python
{{EXAMPLES}}
```

Important guidance for hidden tests:
- Read the FULL problem statement, not just the example. Hidden tests check edge
  cases: empty input, single element, negative numbers, zeros, duplicates, and
  boundary values.
- When the function returns a pair/tuple of VALUES SELECTED FROM the input (for
  example a pair with the highest product), preserve the original relative order
  in which those values appear in the input (do not sort or reverse them).
- When the task asks for elements that appear in EXACTLY ONE of two tuples or
  collections (dissimilar / symmetric-difference elements, e.g. "find the
  dissimilar elements in the given two tuples"), implement it with the set
  symmetric difference and wrap it in a tuple:
  `return tuple(set(tup1) ^ set(tup2))`
  Do NOT concatenate the per-tuple differences in input order and do NOT sort —
  the reference output ordering comes from set iteration, and the hidden tests
  expect exactly that ordering.
- Prefer simple, canonical solutions using the standard library.
- Match the example's exact return type and ordering (tuple vs list vs string,
  and the order of returned values). Do NOT "fix" or "improve" behavior that the
  example intentionally defines, even if it seems unintuitive — follow the example
  literally (e.g. if the example returns 0 for a given input, keep that).
- Do not over-engineer: add only the handling needed to satisfy the stated problem.

Reply with the complete solution in a single ```python code block.
