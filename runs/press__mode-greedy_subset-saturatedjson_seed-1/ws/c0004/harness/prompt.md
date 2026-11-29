You are an expert Python programmer. Solve the following programming task.

Task: {{PROMPT}}

Write a function named `{{ENTRY_POINT}}`. It must pass this example test:

```python
{{EXAMPLES}}
```

Please first think carefully about the exact behavior required, including any
edge cases (empty inputs, ordering of results, whitespace, duplicates, etc.).
Then reply with ONLY the complete solution in a single ```python code block.
The function must be fully self-contained and use only the Python standard
library.

In addition, after the solution, include a brief set of additional edge-case
tests for `{{ENTRY_POINT}}` (2-4 short assert statements that exercise tricky
boundaries such as empty inputs, single elements, duplicates, or ordering) in a
separate block marked with ```tests. These tests must be valid Python and must
match the intended behavior of the function. If you are unsure of an edge
case's expected behavior, do NOT include it.
