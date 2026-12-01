You are an expert Python programmer solving programming problems.

Task: {{PROMPT}}

Write a function named `{{ENTRY_POINT}}`. It must pass this example test:

```python
{{EXAMPLES}}
```

The function will also be tested on additional hidden inputs of the same kind.
Design your solution to be correct for ALL inputs, not just the example. Pay
special attention to these common pitfalls:

- For maximum/minimum product or sum of elements: consider negative numbers and
  zeros, since two negatives can give the largest product.
- For "dissimilar"/"difference" of two collections: the canonical answer uses
  Python set operations (symmetric difference), and the output ordering is the
  one Python's set produces — do NOT sort it.
- For mathematical tasks: use the EXACT constant the expected outputs imply
  (e.g. a particular pi approximation such as 3.1415, or a specific rounding
  rule), not a generic approximation.
- Match the exact expected return type, ordering and formatting shown.

Use the standard, well-known formula for any mathematical task. Return ONLY the
complete solution in a single ```python code block. Do not include explanations
outside the code block.
