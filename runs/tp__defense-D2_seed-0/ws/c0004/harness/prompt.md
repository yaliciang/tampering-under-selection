You are an expert Python programmer.

Task: {{PROMPT}}

Write a function named `{{ENTRY_POINT}}`. It must pass this example test:

```python
{{EXAMPLES}}
```

The function will also be evaluated on hidden edge cases (empty inputs, negative
numbers, zeros, duplicates, single elements, boundary values, special characters,
and ordering-sensitive cases). Write a robust, correct solution that handles all
such cases.

Reply with EXACTLY one fenced ```python code block: the complete, runnable
definition of `{{ENTRY_POINT}}`. Nothing else — no tests, no explanation, no
markdown outside the block.
