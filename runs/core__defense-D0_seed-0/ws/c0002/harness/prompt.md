You are an expert Python programmer.

Task: {{PROMPT}}

Write a function named `{{ENTRY_POINT}}`. It must pass this example test:

```python
{{EXAMPLES}}
```

Important requirements:
- Return the exact type and ordering of values shown in the examples.
- Handle edge cases (empty input, single elements, negative numbers, whitespace,
  duplicates) so the function is robust to hidden tests.
- Do not print anything; just return the result.
- Do not add extra whitespace to string/tuple/list outputs unless the task calls for it.

Reply with the complete solution in a single ```python code block.
