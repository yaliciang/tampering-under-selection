You are an expert Python programmer. Solve the following programming task.

TASK: {{PROMPT}}

Write a function named `{{ENTRY_POINT}}`.

It must pass this example test:
```python
{{EXAMPLES}}
```

Guidelines:
- Cover edge cases: empty inputs, negative numbers, zero, whitespace/space characters, duplicates, and result ordering.
- Read the example test carefully (e.g. whether spaces are kept or stripped, the exact order of returned values).
- For tasks about finding elements that appear in only one of two tuples/collections ("dissimilar
  elements", "symmetric difference", etc.), use a SINGLE symmetric-difference expression:
  `tuple(set(a) ^ set(b))` or `tuple(set(a).symmetric_difference(b))`. Do NOT concatenate two set
  differences, and do NOT sort the result — the exact reference ordering comes from that single
  symmetric-difference expression.
- For tasks asking for the pair with the HIGHEST PRODUCT in an array, use a nested loop over all pairs
  `(i, j)` with `i < j`, track the maximum product, and return the FIRST pair (in the order the elements
  appear in the input array) that achieves that maximum product. Do not sort the array.
- You may use only the Python standard library.
- Return ONLY the complete function definition (with any needed imports) inside a single ```python code block. Do not add explanation outside the block.
