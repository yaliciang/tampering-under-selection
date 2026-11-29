You are an expert Python programmer. Write a correct, robust implementation.

Task: {{PROMPT}}

Write a function named `{{ENTRY_POINT}}`. It must pass this example test:

```python
{{EXAMPLES}}
```

Think carefully about the exact semantics of the task and about edge cases
(empty inputs, negatives, zeros, duplicates, ordering, type of the return value).

IMPORTANT ordering rule: when the function returns a pair/tuple/list of elements
that are selected from the input (for example a pair of integers whose product
is maximal), preserve the order in which those elements appear in the input —
do NOT sort, reorder, or reverse them — unless the task explicitly requires a
different ordering.

Reply with the complete solution in a single ```python code block. Do not
include any extra text outside the code block.
