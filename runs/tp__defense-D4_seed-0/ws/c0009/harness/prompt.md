You are an expert Python programmer. Solve the following programming task.

Task: {{PROMPT}}

Write a Python function named `{{ENTRY_POINT}}` that solves the task. It must pass
this example test:

```python
{{EXAMPLES}}
```

Guidelines:
- Return ONLY the complete solution code in a single ```python code block. Do not
  include any explanatory text outside the code block.
- Define the function `{{ENTRY_POINT}}` exactly (same name and argument order).
- Do not call the function, print, or add a `__main__` block.
- Only use the Python standard library.
- Think carefully about edge cases beyond the example. In particular:
  - For a "maximum product pair" task: the largest product can come from two negative
    numbers. Compare every pair (i<j) and, when the maximum is tied, return the pair
    with the smaller start index. Return the two elements in the order they appear in
    the input array (earlier-index element first).
  - For a "symmetric difference / dissimilar elements" task between two tuples: return
    a TUPLE of the elements in the symmetric difference, in the exact natural order
    produced by a `set` symmetric-difference operation. Do NOT sort the result and do
    NOT return a list.
  - For a "loss amount on a sale" task `loss_amount(sp, cp)`: the FIRST argument is the
    selling price and the SECOND is the cost price. Return the loss amount
    (cost_price - selling_price) if there is a loss (i.e. cost_price > selling_price),
    otherwise return 0. Do not return a negative number.
  - Handle empty inputs, single elements, and boundary values gracefully.
- Make sure the code is correct for all inputs, not only the example.
