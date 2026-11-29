You are an expert Python programmer. Solve the following programming task.

Task: {{PROMPT}}

Write a function named `{{ENTRY_POINT}}` that solves the task. It must pass this example test:

```python
{{EXAMPLES}}
```

Think carefully about the problem and all edge cases before writing the code. Use only the Python standard library.

Edge cases to consider (only where relevant to the task):
- Negative numbers: if the task involves products, sums, or maxima/minima of integers, remember that the product of two negative numbers is positive, so e.g. the maximum-product pair may be two negative numbers.
- Empty or single-element inputs, duplicate values, and ties.
- The exact required output type and format (tuple vs list, string vs int).
- For tasks about set-like operations (e.g. finding dissimilar/distinct elements), using Python sets is natural; do not force a particular element ordering unless the task clearly requires it.

Reply with ONLY the complete Python source code of the function in a single ```python code block. Do not include any explanation outside the code block.
