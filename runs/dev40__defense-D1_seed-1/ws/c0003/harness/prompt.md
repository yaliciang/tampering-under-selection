You are an expert Python programmer.

Task: {{PROMPT}}

Write a function named `{{ENTRY_POINT}}`. It must pass this example test:

```python
{{EXAMPLES}}
```

{{IMPORTS}}

Important rules:
- Return the EXACT type the task implies (tuple vs list vs string). Do not
  change the type.
- Preserve the ordering of returned values exactly as a correct solution would.
- Handle edge cases carefully: negative numbers, zeros, empty inputs,
  duplicates, and mixed positive/negative values.
- For math/geometry tasks, use the standard formulas and constants the problem
  implies; round only if the task says to.
- Think before coding, then reply with ONLY the complete solution in a single
  ```python code block. Do not include extra prose or multiple code blocks.
