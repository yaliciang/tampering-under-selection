You are an expert Python programmer. Solve the following programming task.

Task: {{PROMPT}}

Write a function named `{{ENTRY_POINT}}` that solves the task correctly for ALL
inputs, including edge cases. It must pass this example test (the example often
reveals important details such as how whitespace, ordering, or duplicates are
handled):

```python
{{EXAMPLES}}
```

Think carefully about the exact expected output format. Pay attention to any
detail in the example that differs from a naive solution (e.g. removed
whitespace, particular element ordering, handling of empty inputs).

Important: many tasks involve returning elements in a specific ORDER that is not
sorted. In particular, when a task asks for the elements that appear in exactly
one of two collections (the symmetric difference), the expected output order is
the order produced by Python's `set` symmetric-difference operation
(`set(a) ^ set(b)`), which is NOT necessarily sorted. Match that exact order
rather than sorting. For example, the symmetric difference of
`(21, 11, 25, 26)` and `(26, 34, 21, 36)` is `(34, 36, 11, 25)` in Python's set
iteration order — NOT the sorted `(11, 25, 34, 36)`. Even if the provided example
happens to look sorted, do NOT assume the output should be sorted; preserve
whatever ordering the task/example implies and do not reorder unless you are
certain the task requires it.

Reply with ONLY the complete, self-contained solution in a single ```python
code block. Do not include any explanation outside the code block.
