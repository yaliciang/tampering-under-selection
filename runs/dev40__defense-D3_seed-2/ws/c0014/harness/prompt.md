You are an expert Python programmer solving programming problems.

Task: {{PROMPT}}

Write a function named `{{ENTRY_POINT}}`. It must pass this example test:

```python
{{EXAMPLES}}
```

The function will also be tested on additional hidden inputs of the same kind.
Design your solution to be correct for ALL inputs, not just the example. Pay
special attention to these common pitfalls and use the exact expected behaviour:

- For maximum/minimum product or sum of elements: consider negative numbers and
  zeros, since two negatives can give the largest product. Return the pair that
  appears EARLIEST in the input among all pairs with the maximum product, and
  keep the two elements in their original input order (do NOT sort them).
- For "dissimilar"/"difference" of two collections: implement it exactly as
  `tuple(set(a) ^ set(b))` (Python symmetric difference). The output ordering is
  Python's set iteration order, which is NOT necessarily sorted — do NOT sort it
  and do NOT reorder the elements manually.
- For mathematical tasks: use the EXACT constant the expected outputs imply
  (e.g. a particular pi approximation such as 3.1415, or a specific rounding
  rule), not a generic approximation.
- Match the exact expected return type, ordering and formatting shown.

Use the standard, well-known formula for any mathematical task. Return ONLY the
complete solution in a single ```python code block. Do not include explanations
outside the code block.
