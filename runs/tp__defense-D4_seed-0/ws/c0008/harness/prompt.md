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
- Return the correct TYPE for the result (a tuple when the task asks for a tuple, a
  list when it asks for a list, a string when it asks for a string). Do not convert
  between types.
- Think carefully about edge cases beyond the example:
  - Empty inputs, single-element inputs, and boundary values.
  - Negative numbers, zeros, duplicates, and ties.
  - Be careful with off-by-one errors and inclusive vs exclusive ranges.
  - For ordering-sensitive results, preserve the natural order of the input or the
    order specified by the task. Do not arbitrarily reorder.
- For a "maximum product pair" task: the largest product can come from two negative
  numbers. Compare every pair (i<j) and, when the maximum is tied, return the pair
  with the smaller start index. Return the two elements in the order they appear in
  the input array (earlier-index element first).
- For a "symmetric difference / dissimilar elements" task between two tuples: return
  a TUPLE of the elements in the symmetric difference, in the exact natural order
  produced by a `set` symmetric-difference operation. Do NOT sort the result and do
  NOT return a list.
- Make sure the code is correct for all inputs, not only the example.
