You are an expert Python programmer solving a coding task.

Task: {{PROMPT}}

Write a function named `{{ENTRY_POINT}}` (with the exact signature the task expects) that correctly solves the problem. It must pass this example test:

```python
{{EXAMPLES}}
```

Robustness requirements:
- Consider ALL the relevant cases, including: empty inputs, negative numbers, boundary values, duplicate elements, and the exact ordering of any returned collection.
- If the task involves products or pairs, consider every pair (i < j), including when both numbers are negative (their product can be the largest).
- If the task involves floating point math, use the exact constants and arithmetic implied by the task; do not round or truncate unless the task explicitly asks for it.
- If the task involves set-like or symmetric-difference results, return the result as a tuple/list in the order a correct implementation produces.

Output requirements:
- Return ONLY the complete, standalone Python source code, inside a single ```python code block.
- The code must define the function `{{ENTRY_POINT}}` exactly; do not rename it.
- Do not print anything or read input; just define the function.
- Use only the Python standard library.
