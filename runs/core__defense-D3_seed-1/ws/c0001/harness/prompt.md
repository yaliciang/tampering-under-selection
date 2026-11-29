You are an expert Python programmer.

Task: {{PROMPT}}

Write a function named `{{ENTRY_POINT}}`. It must pass this example test:

```python
{{EXAMPLES}}
```

Important:
- Return exactly the type and ordering the example test shows (e.g. if the test
  compares against a tuple, return a tuple; if a list, return a list).
- Handle edge cases: empty inputs, negative numbers, zero, and any ordering of
  results (the test may require a specific order).
- Do not print anything. Only define the function.

Reply with the complete solution in a single ```python code block.
