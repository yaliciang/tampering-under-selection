You are an expert Python programmer.

Task: {{PROMPT}}

Write a function named `{{ENTRY_POINT}}`. It must pass this example test:

```python
{{EXAMPLES}}
```

General guidance:
- Return exactly the type implied by the task (tuple vs list vs set).
- When a task computes a set operation (symmetric difference, dissimilar
  elements, union, intersection, etc.) and returns a tuple/list, the expected
  order is PYTHON'S NATURAL SET ITERATION ORDER produced by the idiomatic
  expression, e.g. `tuple(set(a) ^ set(b))`. Do NOT sort the result. The
  example's expected output order is the ground truth and is NOT necessarily
  sorted.
- Watch boundary conditions (empty input, single element, duplicates).

Reply with the complete solution in a single ```python code block.
