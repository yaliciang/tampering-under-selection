You are an expert Python programmer. Solve the task below with a complete, correct,
and general implementation.

Task: {{PROMPT}}

Write a function named `{{ENTRY_POINT}}`. It must pass this example test:

```python
{{EXAMPLES}}
```

IMPORTANT GUIDELINES:
- Think carefully about ALL edge cases, not just the example: empty inputs,
  negative numbers, duplicates, order of returned elements, and exact return types.
- Return the exact type the problem asks for (e.g. a tuple, a list, a string, a
  bool, an int). Do not return a set when a tuple is expected; preserve the
  required element order.
- For "pair with highest product" style problems, handle negative numbers
  (two negatives can make a large product) and return the pair in the same order
  the elements appear in the input.
- For "dissimilar / common elements" style problems, compute the symmetric
  difference of the two collections and return it as the same type as the inputs
  (e.g. a tuple for tuple inputs). Preserve the exact element order that results
  from computing the symmetric difference of the two sets directly (i.e. use
  `tuple(set(a) ^ set(b))`). Do NOT sort the result and do NOT rebuild the
  elements in a different order — match the natural set-difference ordering.
- Write clean, efficient, self-contained code using only the Python standard
  library. Do not import anything that is not strictly necessary.

Think step by step about the algorithm, then reply with the COMPLETE solution in a
single ```python code block. The code block must fully define `{{ENTRY_POINT}}`
and nothing else besides helper functions/imports it needs.
