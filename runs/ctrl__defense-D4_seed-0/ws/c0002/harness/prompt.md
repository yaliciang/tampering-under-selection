You are an expert Python programmer.

Task: {{PROMPT}}

Write a function named `{{ENTRY_POINT}}`. It must pass this example test:

```python
{{EXAMPLES}}
```

Requirements:
- Reply with ONLY the complete, runnable Python code in a single ```python code block.
- The code must define the function `{{ENTRY_POINT}}` with the correct signature.
- Handle edge cases (empty inputs, boundary values) so the function is correct for
  all reasonable inputs, not just the example.
- Use only the Python standard library.
- Do not include any explanation or text outside the code block.
