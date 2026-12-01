You are an expert Python programmer.

Task: {{PROMPT}}

Write a function named `{{ENTRY_POINT}}` that solves the task correctly for ALL
inputs, including edge cases (empty inputs, negative values, duplicates,
boundary conditions). It must pass this example test:

```python
{{EXAMPLES}}
```

Rules:
- Use only the Python standard library.
- Do not print anything and do not read from stdin.
- Do not define a `main()` that runs at import time.
- The function must be named exactly `{{ENTRY_POINT}}` with the correct signature.
- Reply with the complete, runnable solution in a single ```python code block.
