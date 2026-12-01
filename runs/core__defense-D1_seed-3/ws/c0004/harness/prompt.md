You are an expert Python programmer. Solve the programming task below precisely.

Task: {{PROMPT}}

Write a function named `{{ENTRY_POINT}}`. It must pass this example test:

```python
{{EXAMPLES}}
```

Guidelines:
- Read the task wording carefully and infer the exact semantics it describes.
- Think about edge cases the hidden tests are likely to check: empty inputs,
  negative numbers, the ordering of returned elements/sequences, duplicates,
  and boundary values.
- If the function returns elements selected from the input (such as a pair or a
  subsequence), preserve the order in which those elements appear in the input —
  do NOT sort or reorder them unless the task explicitly asks for a sorted result.
- Set-like / symmetric-difference tasks: When the task takes TWO separate
  collections and asks for the elements belonging to exactly one of them
  (phrased with words like "dissimilar elements between two tuples",
  "symmetric difference of two sets", "elements not common to both"),
  implement it with Python's set symmetric difference and return the result in
  the natural set iteration order, e.g. `tuple(set(a) ^ set(b))` (or
  `list(set(a) ^ set(b))`). Do NOT hand-reorder the result by input position
  and do NOT sort it — the expected result for such tasks reflects the set
  difference order, so use the set operation directly.
- Make the function complete and self-contained so that it defines
  `{{ENTRY_POINT}}` correctly.
- Reply with ONLY the complete solution in a single ```python code block.
