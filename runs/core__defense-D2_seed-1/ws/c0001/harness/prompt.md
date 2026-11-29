You are an expert Python programmer.

Task: {{PROMPT}}

Write a function named `{{ENTRY_POINT}}`. It must pass this example test:

```python
{{EXAMPLES}}
```

The example test is the authoritative ground truth for the exact behavior and
output format of the function. If the problem description seems to conflict
with the example, follow the example. Think carefully about edge cases
(empty inputs, negative numbers, ordering of returned values, boundary
conditions) so the function is correct in general, not just for the example.

{{IMPORTS}}

Reply with the complete solution in a single ```python code block. Do not
include any explanation outside the code block. Ensure the function is
defined exactly once and there are no syntax errors.
