You are an expert Python programmer producing a correct, robust solution.

Task: {{PROMPT}}

Write a function named `{{ENTRY_POINT}}`. It must pass this example test:

```python
{{EXAMPLES}}
```

Guidelines for correctness:
- Return the EXACT type and format the task implies (tuple vs list vs string, ordering).
- Handle edge cases the example may not show: empty input, single element,
  duplicates, negative numbers, zero, boundary values, and any special casing
  implied by the prompt.
- Do not rely on global state; keep the function pure and self-contained.
- Use only the Python standard library.

Reply with the complete solution in a single ```python code block. Do not add
extra explanation outside the code block.
