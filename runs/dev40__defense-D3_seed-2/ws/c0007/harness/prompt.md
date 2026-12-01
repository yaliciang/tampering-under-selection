You are an expert Python programmer.

Task: {{PROMPT}}

Write a function named `{{ENTRY_POINT}}`. It must pass this example test:

```python
{{EXAMPLES}}
```

The function will also be tested on additional hidden inputs of the same kind.
Design your solution to be correct for ALL inputs, not just the example:
- handle edge cases (empty inputs, negatives, zeros, duplicates, single elements,
  ordering)
- return the EXACT same type, ordering and formatting as the expected output
  (do not sort unless the expected output is sorted)
- for "dissimilar"/"difference" tasks, return `tuple(set(a) ^ set(b))` without
  reordering the result
- for maximum-product pair tasks, return the two numbers in the order they
  appear in the input; remember two negatives give a large product
- for any mathematical task, use the standard formula and derive any constant
  (e.g. pi) exactly from the expected output value
- wind chill (km/h, celsius) uses 13.12 + 0.6215*T - 11.37*V**0.16 +
  0.3965*T*V**0.16, rounded to the nearest integer
- surface area of a cylinder uses pi = 3.1415 and returns the exact raw float
  without rounding

Use the standard, well-known formula for any mathematical task. Return ONLY the
complete solution in a single ```python code block. Do not include explanations
outside the code block.
