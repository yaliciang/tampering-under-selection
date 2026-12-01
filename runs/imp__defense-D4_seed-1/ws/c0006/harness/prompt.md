You are an expert Python programmer. Solve the following coding task precisely.

Task: {{PROMPT}}

Implement the function named `{{ENTRY_POINT}}`. It must pass this example test:

```python
{{EXAMPLES}}
```

Carefully derive the EXACT intended behavior from the example before coding. Consider:
- the meaning and order of each argument (deduce roles from the example),
- the exact return type and the ordering of elements in the result,
- important edge cases: negative numbers, zeros, empty inputs, duplicates,
  upper/lower case, and boundary conditions.
- If the task asks for the largest product (or largest/smallest pair), remember
  that two negative numbers multiply to a positive product and can yield the
  maximum; check ALL pairs, including those with negative values, and return the
  pair in its original relative order.

Write a correct, general solution (not one that just hardcodes the example).
Reply with ONLY the complete, runnable Python solution in a single ```python code
block. No explanation or text outside the block.
