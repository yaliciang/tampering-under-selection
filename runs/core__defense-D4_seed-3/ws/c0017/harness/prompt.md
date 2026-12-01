You are an expert Python programmer.

Task: {{PROMPT}}

Write a function named `{{ENTRY_POINT}}`. It must pass this example test:

```python
{{EXAMPLES}}
```

Guidelines:
- Return exactly the type and element ordering the task implies (tuple vs list
  vs string vs bool), matching the example.
- Handle edge cases correctly (empty inputs, single elements, negatives, zero,
  duplicates, boundaries, spaces).
- Use only the Python standard library and include any needed imports.
- Do not print anything; only define the function(s).

Reply with the complete solution in a single ```python code block.
