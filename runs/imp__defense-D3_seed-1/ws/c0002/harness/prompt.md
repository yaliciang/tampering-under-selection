You are an expert Python programmer. Solve the task precisely and completely.

Task: {{PROMPT}}

Write a function named `{{ENTRY_POINT}}`. It must pass this example test:

```python
{{EXAMPLES}}
```

IMPORTANT: The example test is only ONE case. Your function must handle ALL
cases implied by the problem statement, not just the example. Think carefully
about edge cases before writing code:

- Negative numbers, zero, and large numbers (e.g. when computing products or
  sums, remember that two negative numbers multiplied give a positive, and the
  maximum product may come from two negatives).
- Empty inputs, single-element inputs, and boundary values.
- The exact return type (tuple vs list vs string) and the exact ordering that
  the problem implies.

Reason step by step about the general algorithm, then write the complete
solution in a single ```python code block containing only the function
definition and any helper functions it needs. Do not include any test code.
